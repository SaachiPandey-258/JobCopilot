import type { ComponentPropsWithRef, InputHTMLAttributes, HTMLAttributes } from "react";

export function Button({ className = "", ...props }: ComponentPropsWithRef<"button">) {
  return <button className={`jc-button ${className}`} {...props} />;
}
export function Input({ className = "", ...props }: InputHTMLAttributes<HTMLInputElement>) {
  return <input className={`jc-input ${className}`} {...props} />;
}
export function Card({ className = "", ...props }: HTMLAttributes<HTMLDivElement>) {
  return <div className={`jc-card ${className}`} {...props} />;
}
export function Badge({ children }: { children: React.ReactNode }) {
  return <span className="jc-badge">{children}</span>;
}
export function LoadingState({ label = "Loading…" }: { label?: string }) {
  return <div className="jc-state" role="status"><span className="jc-loader" aria-hidden="true" />{label}</div>;
}
export function ErrorState({ message, onRetry }: { message: string; onRetry: () => void }) {
  return <div className="jc-state jc-error" role="alert"><p>{message}</p><Button type="button" onClick={onRetry}>Retry</Button></div>;
}
export function EmptyState({ children }: { children: React.ReactNode }) {
  return <Card className="jc-state"><p>{children}</p></Card>;
}
