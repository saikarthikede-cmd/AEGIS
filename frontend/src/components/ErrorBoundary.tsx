import { Component } from "react";
import type { ErrorInfo, ReactNode } from "react";

interface ErrorBoundaryProps {
  children: ReactNode;
}

interface ErrorBoundaryState {
  error: Error | null;
}

/**
 * Catches render-time errors so a single failing component cannot blank the
 * whole desktop window. Errors are shown as a recoverable panel; nothing is
 * reported off-machine.
 */
export class ErrorBoundary extends Component<ErrorBoundaryProps, ErrorBoundaryState> {
  state: ErrorBoundaryState = { error: null };

  static getDerivedStateFromError(error: Error): ErrorBoundaryState {
    return { error };
  }

  componentDidCatch(error: Error, info: ErrorInfo): void {
    // Local console only; AEGIS has no telemetry or crash reporting.
    console.error("Unhandled UI error:", error, info.componentStack);
  }

  private reset = (): void => {
    this.setState({ error: null });
  };

  render(): ReactNode {
    const { error } = this.state;
    if (!error) return this.props.children;

    return (
      <div className="flex h-full items-center justify-center bg-surface-950 p-6">
        <div
          role="alert"
          className="w-full max-w-lg rounded-xl border border-danger-400/30 bg-danger-400/10 p-6 text-sm text-slate-200"
        >
          <h1 className="text-base font-semibold text-danger-400">Something went wrong</h1>
          <p className="mt-2 text-slate-400">
            The interface hit an unexpected error. Your data was not sent anywhere.
          </p>
          <pre className="mt-3 max-h-40 overflow-auto rounded-lg border border-edge bg-surface-950 p-3 font-mono text-xs text-slate-400">
            {error.message}
          </pre>
          <button
            onClick={this.reset}
            className="mt-4 rounded-lg bg-accent-500 px-3 py-1.5 text-sm font-medium text-surface-950 hover:bg-accent-400"
          >
            Try again
          </button>
        </div>
      </div>
    );
  }
}
