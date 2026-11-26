import { defineConfig } from 'vite';

const target = new URL(process.env.CLASSMARK_API_TARGET || 'http://127.0.0.1:8000');
if (target.protocol !== 'https:' && target.origin !== 'http://127.0.0.1:8000') {
  throw new Error('CLASSMARK_API_TARGET must use HTTPS for a remote backend.');
}
const proxy = { '/api': { target: target.origin, changeOrigin: true } };
export default defineConfig({ server: { proxy }, preview: { proxy } });
