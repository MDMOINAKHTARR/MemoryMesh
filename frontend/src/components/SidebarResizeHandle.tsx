import { useEffect, useRef, useState, type PointerEvent } from "react";

export function useSidebarWidth(key: string, initial: number) {
  const [width, setWidth] = useState(() => {
    try {
      const stored = Number(localStorage.getItem(key));
      return Number.isFinite(stored) && stored > 0 ? stored : initial;
    } catch {
      return initial;
    }
  });

  useEffect(() => {
    const timer = window.setTimeout(() => {
      try {
        localStorage.setItem(key, String(width));
      } catch {
        // Resizing still works when browser storage is unavailable.
      }
    }, 150);
    return () => window.clearTimeout(timer);
  }, [key, width]);

  return [width, setWidth] as const;
}

interface SidebarResizeHandleProps {
  label: string;
  controls: string;
  width: number;
  min: number;
  max: number;
  defaultWidth: number;
  side: "left" | "right";
  onResize: (width: number) => void;
  onDragChange?: (dragging: boolean) => void;
}

export function SidebarResizeHandle({
  label, controls, width, min, max, defaultWidth, side, onResize, onDragChange,
}: SidebarResizeHandleProps) {
  const drag = useRef<{ startX: number; startWidth: number; pointer: number } | null>(null);
  const direction = side === "left" ? 1 : -1;
  const resize = (next: number) => onResize(Math.round(Math.min(max, Math.max(min, next))));

  function finish(event: PointerEvent<HTMLDivElement>) {
    if (drag.current?.pointer !== event.pointerId) return;
    drag.current = null;
    onDragChange?.(false);
    if (event.currentTarget.hasPointerCapture(event.pointerId)) {
      event.currentTarget.releasePointerCapture(event.pointerId);
    }
  }

  return (
    <div
      role="separator"
      aria-label={label}
      aria-controls={controls}
      aria-orientation="vertical"
      aria-valuemin={min}
      aria-valuemax={max}
      aria-valuenow={width}
      aria-valuetext={`${width} pixels`}
      title={`${label} — drag or use arrow keys. Double-click to reset.`}
      tabIndex={0}
      className="sidebar-resize"
      data-side={side}
      onPointerDown={(event) => {
        if (!event.isPrimary || event.button !== 0 || max <= min) return;
        event.preventDefault();
        event.currentTarget.focus({ preventScroll: true });
        event.currentTarget.setPointerCapture(event.pointerId);
        drag.current = { startX: event.clientX, startWidth: width, pointer: event.pointerId };
        onDragChange?.(true);
      }}
      onPointerMove={(event) => {
        const active = drag.current;
        if (active?.pointer === event.pointerId) resize(active.startWidth + (event.clientX - active.startX) * direction);
      }}
      onPointerUp={finish}
      onPointerCancel={finish}
      onLostPointerCapture={finish}
      onDoubleClick={() => resize(defaultWidth)}
      onKeyDown={(event) => {
        const amount = event.shiftKey ? 32 : 12;
        if (event.key === "ArrowLeft") resize(width - amount * direction);
        else if (event.key === "ArrowRight") resize(width + amount * direction);
        else if (event.key === "Home") resize(min);
        else if (event.key === "End") resize(max);
        else return;
        event.preventDefault();
      }}
    />
  );
}
