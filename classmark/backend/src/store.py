"""DynamoDB access patterns shared by the Lambda, seed script and local runner."""
import os

import boto3
from boto3.dynamodb.conditions import Attr, Key
from botocore.exceptions import ClientError


class Store:
    def __init__(self):
        dynamo = boto3.resource("dynamodb", endpoint_url=os.getenv("DYNAMODB_ENDPOINT"))
        self.table = dynamo.Table(os.environ["TABLE_NAME"])
        self.client = self.table.meta.client

    def get(self, pk, sk):
        return self.table.get_item(Key={"pk": pk, "sk": sk}, ConsistentRead=True).get("Item")

    def query(self, pk, prefix):
        params = {
            "KeyConditionExpression": Key("pk").eq(pk) & Key("sk").begins_with(prefix),
            "ConsistentRead": True,
        }
        while True:
            page = self.table.query(**params)
            yield from page["Items"]
            if not page.get("LastEvaluatedKey"):
                break
            params["ExclusiveStartKey"] = page["LastEvaluatedKey"]

    def put(self, item, *, unique=False):
        args = {"ConditionExpression": "attribute_not_exists(pk)"} if unique else {}
        try:
            self.table.put_item(Item=item, **args)
            return True
        except ClientError as error:
            if not is_conditional(error):
                raise
            return False

    def administrative_directory(self):
        """Read only directory fields, including accounts provisioned before the admin portal."""
        params = {
            "FilterExpression": (
                (Attr("pk").begins_with("FACULTY#") & Attr("sk").eq("PROFILE"))
                | (Attr("pk").begins_with("COURSE#") & (
                    Attr("sk").eq("META") | Attr("sk").begins_with("STUDENT#")
                ))
            ),
            "ProjectionExpression": "pk, sk, #name, #id, #code, #owner, rollNumber",
            "ExpressionAttributeNames": {
                "#name": "name", "#id": "id", "#code": "code", "#owner": "facultyId",
            },
            "ConsistentRead": True,
        }
        while True:
            page = self.table.scan(**params)
            yield from page["Items"]
            if not page.get("LastEvaluatedKey"):
                break
            params["ExclusiveStartKey"] = page["LastEvaluatedKey"]

    def provision(self, items):
        self.client.transact_write_items(TransactItems=[
            {"Put": {
                "TableName": self.table.name, "Item": item,
                "ConditionExpression": "attribute_not_exists(pk)",
            }}
            for item in items
        ])

    def delete(self, pk, sk):
        self.table.delete_item(Key={"pk": pk, "sk": sk})

    def throttle(self, key, now, window, limit):
        bucket = now // window
        try:
            self.table.update_item(
                Key={"pk": f"RATE#{key}", "sk": str(bucket)},
                UpdateExpression="SET #ttl = :ttl ADD attempts :one",
                ConditionExpression="attribute_not_exists(attempts) OR attempts < :limit",
                ExpressionAttributeNames={"#ttl": "ttl"},
                ExpressionAttributeValues={
                    ":one": 1, ":limit": limit, ":ttl": (bucket + 2) * window,
                },
            )
            return True
        except ClientError as error:
            if not is_conditional(error):
                raise
            return False

    def mutate_session(self, session, now, update, values):
        try:
            result = self.table.update_item(
                Key={"pk": session["pk"], "sk": session["sk"]},
                UpdateExpression=update,
                ConditionExpression="#state = :open AND expiresAt > :now",
                ExpressionAttributeNames={"#state": "state"},
                ExpressionAttributeValues={":now": now, ":open": "open", **values},
                ReturnValues="ALL_NEW",
            )
            return result["Attributes"]
        except ClientError as error:
            if not is_conditional(error):
                raise
            return None

    def write_correction(self, request, event, *, mark=None, review=False):
        """Keep the case, audit event and any new attendance mark in one transaction."""
        def put(item, **conditions):
            return {"Put": {"TableName": self.table.name, "Item": item, **conditions}}

        empty = {"ConditionExpression": "attribute_not_exists(pk)"}
        request_condition = {
            "ConditionExpression": "#decision = :pending",
            "ExpressionAttributeNames": {"#decision": "decision"},
            "ExpressionAttributeValues": {":pending": "pending"},
        } if review else empty
        actions = [put(request, **request_condition), put(event, **empty)]
        if mark is not None:
            actions.append(put(mark, **empty))
        else:
            actions.append({"ConditionCheck": {
                "TableName": self.table.name,
                "Key": {"pk": f"MARK#{request['sessionId']}", "sk": f"STUDENT#{request['rollNumber']}"},
                **empty,
            }})
        try:
            self.client.transact_write_items(TransactItems=actions)
            return True
        except ClientError as error:
            codes = {reason.get("Code") for reason in error.response.get("CancellationReasons", [])}
            if error.response["Error"]["Code"] == "TransactionCanceledException" and codes.intersection(
                {"ConditionalCheckFailed", "TransactionConflict"}
            ):
                return False
            raise

    def mark(self, session, attendance, now):
        """Check token, session and enrollment in the same write as the unique mark."""
        student_pk = session["pk"]
        student_sk = f"STUDENT#{attendance['rollNumber']}"
        table = self.table.name
        try:
            # A Table resource's client serializes Python values for DynamoDB.
            self.client.transact_write_items(TransactItems=[
                {"ConditionCheck": {
                    "TableName": table, "Key": {"pk": session["pk"], "sk": session["sk"]},
                    "ConditionExpression": "#state = :open AND expiresAt > :now AND nonce = :nonce",
                    "ExpressionAttributeNames": {"#state": "state"},
                    "ExpressionAttributeValues": {
                        ":open": "open", ":now": now, ":nonce": session["nonce"],
                    },
                }},
                {"ConditionCheck": {
                    "TableName": table, "Key": {"pk": student_pk, "sk": student_sk},
                    "ConditionExpression": "credentialHash = :verified",
                    "ExpressionAttributeValues": {":verified": attendance["verifiedHash"]},
                }},
                {"Put": {
                    "TableName": table,
                    "Item": {k: v for k, v in attendance.items() if k != "verifiedHash"},
                    "ConditionExpression": "attribute_not_exists(pk)",
                }},
            ])
            return "written"
        except ClientError as error:
            if error.response["Error"]["Code"] != "TransactionCanceledException":
                raise
            codes = [reason.get("Code") for reason in error.response.get("CancellationReasons", [])]
            if len(codes) == 3:
                for index, failure in enumerate(("session", "student", "duplicate")):
                    if codes[index] == "ConditionalCheckFailed":
                        return failure
            if "TransactionConflict" in codes:
                return "retry"
            raise


def is_conditional(error):
    return error.response["Error"]["Code"] == "ConditionalCheckFailedException"
