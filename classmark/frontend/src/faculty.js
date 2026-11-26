import { createContext, useContext } from 'react';

export const Faculty = createContext(null);
export const useFaculty = () => useContext(Faculty);
