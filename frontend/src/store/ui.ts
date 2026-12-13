import { create } from "zustand";

export type ImportMode = "zip" | "git" | "github";

interface UiState {
  importMode: ImportMode | null;
  openImport: (mode: ImportMode) => void;
  closeImport: () => void;
}

export const useUiStore = create<UiState>((set) => ({
  importMode: null,
  openImport: (mode) => set({ importMode: mode }),
  closeImport: () => set({ importMode: null }),
}));
