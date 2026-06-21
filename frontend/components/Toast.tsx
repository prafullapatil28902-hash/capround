"use client";
import { create } from "zustand";
import { CheckCircle2, Info, X, XCircle } from "lucide-react";

type Kind = "success" | "error" | "info";
interface Toast { id: number; kind: Kind; message: string; }

interface ToastState {
  toasts: Toast[];
  push: (kind: Kind, message: string) => void;
  dismiss: (id: number) => void;
}

export const useToast = create<ToastState>((set) => ({
  toasts: [],
  push: (kind, message) => {
    const id = Date.now() + Math.random();
    set((s) => ({ toasts: [...s.toasts, { id, kind, message }] }));
    setTimeout(() => set((s) => ({ toasts: s.toasts.filter((t) => t.id !== id) })), 4500);
  },
  dismiss: (id) => set((s) => ({ toasts: s.toasts.filter((t) => t.id !== id) })),
}));

const ICONS = { success: CheckCircle2, error: XCircle, info: Info };
const STYLES: Record<Kind, string> = {
  success: "border-green-300 bg-green-50 text-green-800 dark:bg-green-900/40 dark:text-green-100",
  error: "border-red-300 bg-red-50 text-red-800 dark:bg-red-900/40 dark:text-red-100",
  info: "border-brand-300 bg-brand-50 text-brand-800 dark:bg-brand-900/40 dark:text-brand-100",
};

export function ToastHost() {
  const { toasts, dismiss } = useToast();
  return (
    <div className="fixed bottom-4 right-4 z-50 flex w-80 flex-col gap-2">
      {toasts.map((t) => {
        const Icon = ICONS[t.kind];
        return (
          <div key={t.id} className={`animate-fade-in flex items-start gap-2 rounded-lg border px-4 py-3 text-sm shadow-lg ${STYLES[t.kind]}`}>
            <Icon size={18} className="mt-0.5 shrink-0" />
            <span className="flex-1">{t.message}</span>
            <X size={14} className="mt-0.5 cursor-pointer opacity-60" onClick={() => dismiss(t.id)} />
          </div>
        );
      })}
    </div>
  );
}
