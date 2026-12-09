"use client";

import {
  DndContext,
  DragOverlay,
  KeyboardSensor,
  MouseSensor,
  TouchSensor,
  defaultDropAnimationSideEffects,
  pointerWithin,
  rectIntersection,
  useDraggable,
  useDroppable,
  useSensor,
  useSensors,
  type DragEndEvent,
  type DragOverEvent,
  type DragStartEvent,
  type DropAnimation,
  type CollisionDetection,
  type KeyboardCoordinateGetter,
} from "@dnd-kit/core";
import { AnimatePresence, motion } from "motion/react";
import { useRef, useState, type SyntheticEvent } from "react";
import { STATUSES, type Application } from "@/lib/api";
import { COLUMN_ACCENT, FollowupBadge, SourceTag, ago, fmtDate, statusLabel } from "./meta";

const CARD_SPRING = { type: "spring", stiffness: 520, damping: 38, mass: 0.7 } as const;

const DROP_BACK: DropAnimation = {
  duration: 220,
  easing: "cubic-bezier(0.2, 0.9, 0.3, 1)",
  sideEffects: defaultDropAnimationSideEffects({ styles: { active: { opacity: "0.35" } } }),
};

/** Arrow keys jump the dragged card to the next column in that direction. */
const columnJump: KeyboardCoordinateGetter = (event, { context, currentCoordinates }) => {
  const dirs: Record<string, [number, number]> = { ArrowRight: [1, 0], ArrowLeft: [-1, 0], ArrowDown: [0, 1], ArrowUp: [0, -1] };
  const dir = dirs[event.code];
  const rect = context.collisionRect;
  if (!dir || !rect) return undefined;
  event.preventDefault();
  const cx = rect.left + rect.width / 2;
  const cy = rect.top + rect.height / 2;
  let best: { x: number; y: number; score: number } | null = null;
  for (const container of context.droppableContainers.getEnabled()) {
    const r = context.droppableRects.get(container.id);
    if (!r) continue;
    const tx = r.left + r.width / 2;
    const ty = r.top + Math.min(r.height / 2, 80);
    const along = (tx - cx) * dir[0] + (ty - cy) * dir[1];
    if (along <= 10) continue;
    const score = along + Math.abs(dir[0] ? ty - cy : tx - cx) * 3;
    if (!best || score < best.score) best = { x: tx, y: ty, score };
  }
  if (!best) return currentCoordinates;
  return { x: currentCoordinates.x + (best.x - cx), y: currentCoordinates.y + (best.y - cy) };
};

/** Drop into whichever column the cursor is over (works for slim collapsed
 *  columns too); keyboard drags have no cursor, so fall back to overlap. */
const cursorFirst: CollisionDetection = (args) => {
  const hits = pointerWithin(args);
  return hits.length ? hits : rectIntersection(args);
};

/** Don't start a keyboard drag from a focused child. */
function guardListeners(listeners: Record<string, Function> | undefined) {
  if (!listeners) return {};
  return Object.fromEntries(
    Object.entries(listeners).map(([name, fn]) => [
      name,
      (e: SyntheticEvent) => {
        if (name === "onKeyDown" && e.target !== e.currentTarget) return;
        fn(e);
      },
    ]),
  );
}

function CardFace({ app }: { app: Application }) {
  return (
    <>
      <div className="flex items-baseline justify-between gap-2">
        <p className="truncate text-sm font-semibold text-slate-800">{app.company}</p>
        <span className="shrink-0 text-[10px] text-slate-400" title={`Last activity ${fmtDate(app.last_activity)}`}>
          {ago(app.last_activity)}
        </span>
      </div>
      <p className="truncate text-xs text-slate-500">{app.role}</p>
      <div className="mt-1.5 flex flex-wrap gap-1">
        <SourceTag source={app.source} small />
        <FollowupBadge app={app} />
      </div>
    </>
  );
}

function DraggableCard({ app, onOpen }: { app: Application; onOpen: (id: number) => void }) {
  const { attributes, listeners, setNodeRef, isDragging } = useDraggable({
    id: app.id,
    data: { status: app.status },
  });
  return (
    <motion.div
      layout="position"
      initial={{ opacity: 0, scale: 0.92, y: -6 }}
      animate={{ opacity: 1, scale: 1, y: 0 }}
      exit={{ opacity: 0, scale: 0.92, transition: { duration: 0.15 } }}
      transition={CARD_SPRING}
    >
      <article
        ref={setNodeRef}
        {...attributes}
        {...guardListeners(listeners as Record<string, Function> | undefined)}
        onClick={() => onOpen(app.id)}
        onKeyUp={(e) => e.key === "Enter" && e.target === e.currentTarget && onOpen(app.id)}
        aria-label={`${app.company}, ${app.role}. Enter to open, space to move.`}
        className={`touch-manipulation select-none rounded-xl border px-2.5 py-2 outline-none transition-[opacity,box-shadow,border-color] duration-150 focus-visible:ring-2 focus-visible:ring-indigo-400 ${
          isDragging
            ? "border-dashed border-slate-300 bg-slate-100 opacity-40"
            : "cursor-grab border-slate-200/70 bg-white hover:border-indigo-200 hover:shadow-md hover:shadow-indigo-500/5 active:cursor-grabbing"
        }`}
      >
        <CardFace app={app} />
      </article>
    </motion.div>
  );
}

function Column({
  status,
  items,
  dragging,
  collapsed,
  onToggle,
  onOpen,
}: {
  status: string;
  items: Application[];
  dragging: Application | null;
  collapsed: boolean;
  onToggle: () => void;
  onOpen: (id: number) => void;
}) {
  const { setNodeRef, isOver } = useDroppable({ id: status });
  const isTarget = isOver && dragging !== null && dragging.status !== status;
  const ring = isTarget ? "border-indigo-200 bg-indigo-50/80 ring-2 ring-indigo-300" : "border-slate-200/80 bg-white/50 backdrop-blur";

  if (collapsed) {
    return (
      <section
        ref={setNodeRef}
        aria-label={`${statusLabel(status)} column`}
        className={`flex w-11 flex-none flex-col items-center rounded-xl border border-t-4 py-3 transition-colors duration-200 ${COLUMN_ACCENT[status]} ${ring}`}
      >
        <button
          onClick={onToggle}
          title={`Show ${statusLabel(status)}`}
          className="flex flex-1 flex-col items-center gap-2 text-slate-500 hover:text-slate-800"
        >
          <span className="rounded-full bg-white px-1.5 text-xs font-medium shadow-sm">{items.length}</span>
          <span className="text-sm font-semibold [writing-mode:vertical-rl]">{statusLabel(status)}</span>
        </button>
      </section>
    );
  }

  return (
    <section
      ref={setNodeRef}
      aria-label={`${statusLabel(status)} column`}
      className={`flex min-w-[208px] flex-1 basis-0 flex-col rounded-2xl border border-t-4 transition-[background-color,box-shadow] duration-200 ${COLUMN_ACCENT[status]} ${ring}`}
    >
      <header className="flex items-center justify-between px-3 pb-2 pt-2.5">
        <h3 className="text-sm font-semibold text-slate-700">{statusLabel(status)}</h3>
        <div className="flex items-center gap-1">
          <motion.span
            key={items.length}
            initial={{ scale: 1.35 }}
            animate={{ scale: 1 }}
            transition={{ type: "spring", stiffness: 500, damping: 20 }}
            className="rounded-full bg-white px-2 text-xs text-slate-600 shadow-sm"
          >
            {items.length}
          </motion.span>
          <button
            onClick={onToggle}
            title={`Collapse ${statusLabel(status)}`}
            aria-label={`Collapse ${statusLabel(status)}`}
            className="rounded p-0.5 text-slate-400 hover:bg-white hover:text-slate-700"
          >
            <svg viewBox="0 0 20 20" className="h-4 w-4" fill="currentColor" aria-hidden>
              <path d="M12.7 5.3a1 1 0 0 1 0 1.4L9.4 10l3.3 3.3a1 1 0 0 1-1.4 1.4l-4-4a1 1 0 0 1 0-1.4l4-4a1 1 0 0 1 1.4 0Z" />
            </svg>
          </button>
        </div>
      </header>
      <div className="flex max-h-[calc(100vh-300px)] min-h-[120px] flex-1 flex-col gap-1.5 overflow-y-auto px-2 pb-2 [scrollbar-width:thin]">
        <AnimatePresence initial={false} mode="popLayout">
          {items.map((a) => (
            <DraggableCard key={a.id} app={a} onOpen={onOpen} />
          ))}
        </AnimatePresence>
        {items.length === 0 && (
          <p
            className={`flex flex-1 items-center justify-center rounded-lg border border-dashed p-3 text-xs transition-colors ${
              dragging ? "border-indigo-200 text-indigo-400" : "border-transparent text-slate-400"
            }`}
          >
            {dragging ? "Drop here" : "Empty"}
          </p>
        )}
      </div>
    </section>
  );
}

export default function Board({
  apps,
  collapsed,
  onToggleColumn,
  onStatusChange,
  onOpen,
}: {
  apps: Application[];
  collapsed: Set<string>;
  onToggleColumn: (status: string) => void;
  onStatusChange: (id: number, status: string) => void;
  onOpen: (id: number) => void;
}) {
  const [activeId, setActiveId] = useState<number | null>(null);
  const [overId, setOverId] = useState<string | null>(null);
  // A drag that ends on the card itself still fires a click; don't open it then.
  const lastDragEnd = useRef(0);
  const open = (id: number) => {
    if (Date.now() - lastDragEnd.current > 250) onOpen(id);
  };
  const sensors = useSensors(
    useSensor(MouseSensor, { activationConstraint: { distance: 5 } }),
    useSensor(TouchSensor, { activationConstraint: { delay: 180, tolerance: 6 } }),
    useSensor(KeyboardSensor, { coordinateGetter: columnJump }),
  );

  const active = activeId === null ? null : (apps.find((a) => a.id === activeId) ?? null);
  const dropAnimation = active && overId && overId !== active.status ? null : DROP_BACK;
  const name = (id: string | number) => apps.find((a) => a.id === Number(id))?.company ?? "card";
  const reset = () => {
    lastDragEnd.current = Date.now();
    setActiveId(null);
    setOverId(null);
  };

  const onDragStart = (e: DragStartEvent) => setActiveId(Number(e.active.id));
  const onDragOver = (e: DragOverEvent) => setOverId(e.over ? String(e.over.id) : null);
  const onDragEnd = (e: DragEndEvent) => {
    const from = e.active.data.current?.status as string | undefined;
    const to = e.over ? String(e.over.id) : null;
    if (to && from && to !== from) onStatusChange(Number(e.active.id), to);
    reset();
  };

  return (
    <DndContext
      id="tracker-dnd"
      sensors={sensors}
      collisionDetection={cursorFirst}
      onDragStart={onDragStart}
      onDragOver={onDragOver}
      onDragEnd={onDragEnd}
      onDragCancel={reset}
      autoScroll={{ threshold: { x: 0.08, y: 0.06 }, acceleration: 8 }}
      accessibility={{
        announcements: {
          onDragStart: ({ active }) => `Picked up ${name(active.id)}.`,
          onDragOver: ({ active, over }) =>
            over ? `${name(active.id)} is over ${statusLabel(String(over.id))}.` : `${name(active.id)} is not over a column.`,
          onDragEnd: ({ active, over }) =>
            over ? `Moved ${name(active.id)} to ${statusLabel(String(over.id))}.` : `${name(active.id)} was dropped.`,
          onDragCancel: ({ active }) => `Cancelled moving ${name(active.id)}.`,
        },
        screenReaderInstructions: {
          draggable:
            "Press space to pick up the card, use the arrow keys to move it to another column, then press space to drop it, or escape to cancel.",
        },
      }}
    >
      <div className="flex gap-2.5 overflow-x-auto pb-2 [scrollbar-width:thin]">
        {STATUSES.map((status) => (
          <Column
            key={status}
            status={status}
            items={apps.filter((a) => a.status === status)}
            dragging={active}
            collapsed={collapsed.has(status)}
            onToggle={() => onToggleColumn(status)}
            onOpen={open}
          />
        ))}
      </div>
      <DragOverlay dropAnimation={dropAnimation} zIndex={50}>
        {active ? (
          <motion.article
            initial={{ scale: 1, rotate: 0 }}
            animate={{ scale: 1.04, rotate: -2 }}
            transition={{ type: "spring", stiffness: 420, damping: 26 }}
            className="w-56 cursor-grabbing rounded-lg border border-indigo-200 bg-white px-2.5 py-2 shadow-[0_18px_40px_-12px_rgba(15,23,42,0.35)]"
          >
            <CardFace app={active} />
          </motion.article>
        ) : null}
      </DragOverlay>
    </DndContext>
  );
}
