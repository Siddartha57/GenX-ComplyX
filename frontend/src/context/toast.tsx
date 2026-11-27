import { createContext, useCallback, useContext, useRef, useState, type ReactNode } from "react";

type Tone = "ok" | "error";
const Ctx = createContext<(msg: string, tone?: Tone) => void>(() => {});

export function ToastProvider({ children }: { children: ReactNode }) {
  const [toast, setToast] = useState<{ msg: string; tone: Tone } | null>(null);
  const timer = useRef<number | undefined>(undefined);
  const notify = useCallback((msg: string, tone: Tone = "ok") => {
    setToast({ msg, tone });
    window.clearTimeout(timer.current);
    timer.current = window.setTimeout(() => setToast(null), tone === "error" ? 6000 : 3800);
  }, []);
  return (
    <Ctx.Provider value={notify}>
      {children}
      {toast && (
        <div className={`toast ${toast.tone === "error" ? "error" : ""}`} role="status" aria-live="polite">
          <span>{toast.tone === "error" ? "!" : "✓"}</span>
          {toast.msg}
        </div>
      )}
    </Ctx.Provider>
  );
}

export const useToast = () => useContext(Ctx);
