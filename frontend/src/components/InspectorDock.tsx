import { useEffect, useLayoutEffect, useRef, useState, type CSSProperties, type ReactNode } from "react";
import { PanelRightClose, ScanLine } from "lucide-react";
import { AnimatePresence, motion, useReducedMotion } from "motion/react";

import { useUIStore } from "@/store/uiStore";
import { SidebarResizeHandle, useSidebarWidth } from "@/components/SidebarResizeHandle";

export const INSPECTOR_ID = "claim-inspector";
export const INSPECTOR_TOGGLE_ID = "claim-inspector-toggle";

interface InspectorDockProps {
  children: ReactNode;
  floating?: boolean;
  id?: string;
  toggleId?: string;
  title?: string;
  expanded?: boolean;
  onExpandedChange?: (open: boolean) => void;
}

const INSPECTOR_WIDTH = 392;
const INSPECTOR_MIN = 292;

export function InspectorDock({
  children, floating = false, id = INSPECTOR_ID, toggleId = INSPECTOR_TOGGLE_ID,
  title = "Claim inspector", expanded, onExpandedChange,
}: InspectorDockProps) {
  const storeOpen = useUIStore((state) => state.inspectorOpen);
  const setStoreOpen = useUIStore((state) => state.setInspectorOpen);
  const open = expanded ?? storeOpen;
  const setOpen = onExpandedChange ?? setStoreOpen;
  const closeButton = useRef<HTMLButtonElement>(null);
  const panel = useRef<HTMLElement>(null);
  const reduceMotion = useReducedMotion();
  const [storedWidth, setWidth] = useSidebarWidth(`memorymesh-${id}-width`, INSPECTOR_WIDTH);
  const [availableWidth, setAvailableWidth] = useState(0);
  const [resizing, setResizing] = useState(false);
  const maxWidth = Math.min(620, Math.max(INSPECTOR_MIN, availableWidth ? availableWidth - 340 : 620));
  const width = Math.min(maxWidth, Math.max(INSPECTOR_MIN, storedWidth));

  function close() {
    setResizing(false);
    setOpen(false);
    document.getElementById(toggleId)?.focus();
  }

  useLayoutEffect(() => {
    const parent = panel.current?.parentElement;
    if (!open || !parent) return;
    const update = () => setAvailableWidth(parent.clientWidth);
    update();
    const observer = new ResizeObserver(update);
    observer.observe(parent);
    return () => observer.disconnect();
  }, [open]);

  useEffect(() => {
    if (open && (floating || window.matchMedia("(max-width: 1023px)").matches)) {
      closeButton.current?.focus({ preventScroll: true });
    }
  }, [floating, open]);

  return (
    <AnimatePresence initial={false}>
      {open && (
        <motion.section
          ref={panel}
          id={id}
          aria-label={title}
          className={floating ? "inspector-dock inspector-dock-floating" : "inspector-dock"}
          data-resizing={resizing && open}
          style={{ "--inspector-width": `${width}px` } as CSSProperties}
          initial={{ opacity: 0, x: reduceMotion ? 0 : 20 }}
          animate={{ opacity: 1, x: 0, pointerEvents: "auto" }}
          exit={{ opacity: 0, x: reduceMotion ? 0 : 16, pointerEvents: "none" }}
          transition={{ duration: reduceMotion ? 0 : 0.23, ease: [0.22, 1, 0.36, 1] }}
          onKeyDown={(event) => {
            if (event.key === "Escape") {
              event.stopPropagation();
              close();
            }
          }}
        >
          <SidebarResizeHandle label={`Resize ${title.toLowerCase()}`} controls={id} side="right"
            width={width} min={INSPECTOR_MIN} max={maxWidth} defaultWidth={INSPECTOR_WIDTH}
            onResize={setWidth} onDragChange={setResizing} />
          <div className="inspector-dock-header">
            <span className="inspector-emblem"><ScanLine aria-hidden="true" className="h-4 w-4" /></span>
            <div className="min-w-0 flex-1">
              <p className="inspector-kicker">{id === INSPECTOR_ID ? "Claim record" : "Decision record"}</p>
              <h2 className="font-serif text-m0 font-semibold leading-tight text-ink">{title}</h2>
            </div>
            <button
              ref={closeButton}
              type="button"
              aria-label={id === INSPECTOR_ID ? "Close inspector" : `Close ${title.toLowerCase()}`}
              title={`Close ${title.toLowerCase()}`}
              onClick={close}
              className="mesh-jump inline-flex h-9 w-9 shrink-0 cursor-pointer items-center justify-center rounded-full text-ink-2"
            >
              <PanelRightClose aria-hidden="true" className="h-4 w-4" />
            </button>
          </div>
          <div className="min-h-0 flex-1">{children}</div>
        </motion.section>
      )}
    </AnimatePresence>
  );
}
