import { createContext, useCallback, useContext, useMemo, useRef, useState, type ReactNode } from 'react';

type ToastKind = 'success' | 'error';
interface ToastItem {
  id: number;
  kind: ToastKind;
  message: string;
}

interface ToastApi {
  success: (message: string) => void;
  error: (message: string) => void;
}

const ToastContext = createContext<ToastApi | null>(null);
const TOAST_MS = 6000;

export function ToastProvider({ children }: { children: ReactNode }) {
  const [items, setItems] = useState<ToastItem[]>([]);
  const nextId = useRef(1);

  const dismiss = useCallback((id: number) => setItems((list) => list.filter((t) => t.id !== id)), []);

  const push = useCallback(
    (kind: ToastKind, message: string) => {
      const id = nextId.current++;
      setItems((list) => [...list.slice(-3), { id, kind, message }]);
      window.setTimeout(() => dismiss(id), TOAST_MS);
    },
    [dismiss],
  );

  const api = useMemo<ToastApi>(
    () => ({ success: (m) => push('success', m), error: (m) => push('error', m) }),
    [push],
  );

  // Две постоянные live-области: они должны существовать ДО появления текста, иначе скринридер его не озвучит
  return (
    <ToastContext.Provider value={api}>
      {children}
      <div className="toasts">
        <div role="status" aria-live="polite">
          {items
            .filter((t) => t.kind === 'success')
            .map((t) => (
              <div key={t.id} className="toast toast--success">
                <span>{t.message}</span>
                <button type="button" className="toast__close" aria-label="Закрыть уведомление" onClick={() => dismiss(t.id)}>
                  ×
                </button>
              </div>
            ))}
        </div>
        <div role="alert" aria-live="assertive">
          {items
            .filter((t) => t.kind === 'error')
            .map((t) => (
              <div key={t.id} className="toast toast--error">
                <span>{t.message}</span>
                <button type="button" className="toast__close" aria-label="Закрыть уведомление" onClick={() => dismiss(t.id)}>
                  ×
                </button>
              </div>
            ))}
        </div>
      </div>
    </ToastContext.Provider>
  );
}

export function useToast(): ToastApi {
  const ctx = useContext(ToastContext);
  if (!ctx) throw new Error('useToast нужно вызывать внутри ToastProvider');
  return ctx;
}