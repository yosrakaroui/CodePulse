import { create } from "zustand";

interface WorkspaceState {
  openTabs: string[];
  activeFile: string;
  assistantOpen: boolean;
  openFile: (path: string) => void;
  closeTab: (path: string) => void;
  reset: () => void;
  setAssistantOpen: (value: boolean) => void;
}

export const useWorkspace = create<WorkspaceState>((set) => ({
  openTabs: [],
  activeFile: "",
  assistantOpen: false,
  openFile: (path) =>
    set((state) => ({
      activeFile: path,
      openTabs: state.openTabs.includes(path) ? state.openTabs : [...state.openTabs, path],
    })),
  closeTab: (path) =>
    set((state) => {
      const tabs = state.openTabs.filter((tab) => tab !== path);
      const active = state.activeFile === path ? (tabs.at(-1) ?? "") : state.activeFile;
      return { openTabs: tabs, activeFile: active };
    }),
  reset: () => set({ openTabs: [], activeFile: "" }),
  setAssistantOpen: (value) => set({ assistantOpen: value }),
}));
