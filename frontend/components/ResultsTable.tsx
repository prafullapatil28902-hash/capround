"use client";
import { useMemo, useState } from "react";
import {
  flexRender, getCoreRowModel, getFilteredRowModel, getPaginationRowModel,
  getSortedRowModel, useReactTable, type ColumnDef, type SortingState,
} from "@tanstack/react-table";
import { ArrowUpDown, Search } from "lucide-react";
import { BAND_META, CHANCE_META } from "@/lib/constants";
import type { CollegeMatch } from "@/lib/types";

export function ResultsTable({ rows }: { rows: CollegeMatch[] }) {
  const [sorting, setSorting] = useState<SortingState>([]);
  const [globalFilter, setGlobalFilter] = useState("");
  const [chanceFilter, setChanceFilter] = useState<string>("All");

  const columns = useMemo<ColumnDef<CollegeMatch>[]>(() => [
    { accessorKey: "rank", header: "#", size: 40 },
    { accessorKey: "college", header: "College" },
    { accessorKey: "college_code", header: "Code", size: 70 },
    { accessorKey: "branch", header: "Branch" },
    {
      accessorKey: "city", header: "City", size: 110,
      cell: (c) => {
        const norm = c.getValue<string>();
        const raw = c.row.original.raw_city;
        return (
          <div>
            <div>{norm}</div>
            {raw && raw.toLowerCase() !== (norm || "").toLowerCase() && (
              <div className="text-[10px] text-slate-400">{raw}</div>
            )}
          </div>
        );
      },
    },
    { accessorKey: "latest_cutoff", header: "Cutoff", size: 80 },
    { accessorKey: "student_percentile", header: "Your %ile", size: 80 },
    {
      accessorKey: "gap", header: "Gap", size: 70,
      cell: (c) => {
        const v = c.getValue<number>();
        return <span className={v >= 0 ? "text-green-600" : "text-red-600"}>{v > 0 ? `+${v}` : v}</span>;
      },
    },
    {
      accessorKey: "band", header: "Band", size: 90,
      cell: (c) => {
        const v = c.getValue<string>(); const m = BAND_META[v] ?? CHANCE_META[v];
        return <span className="chip" style={{ background: m.bg, color: m.color }} title={c.row.original.band_reason}>{v}</span>;
      },
    },
    {
      accessorKey: "chance", header: "Chance", size: 100,
      cell: (c) => {
        const v = c.getValue<string>(); const m = CHANCE_META[v];
        return <span className="chip" style={{ background: m.bg, color: m.color }}>{v}</span>;
      },
    },
    {
      id: "history", header: "Cutoff History (by round)", size: 180, enableSorting: false,
      cell: (c) => {
        const h = c.row.original.history || {};
        const keys = Object.keys(h).sort();
        if (keys.length === 0) return <span className="text-slate-400">—</span>;
        return (
          <span className="text-xs tabular-nums">
            {keys.map((r) => <span key={r} className="mr-2">R{r}:<b>{h[r].toFixed(2)}</b></span>)}
          </span>
        );
      },
    },
    {
      accessorKey: "probability", header: "Prob %", size: 90,
      cell: (c) => {
        const v = c.getValue<number>();
        const col = v >= 80 ? "#22c55e" : v >= 60 ? "#84cc16" : v >= 35 ? "#eab308" : "#f87171";
        return (
          <div className="flex items-center gap-2">
            <div className="h-1.5 w-12 rounded-full bg-slate-200 dark:bg-slate-700">
              <div className="h-1.5 rounded-full" style={{ width: `${v}%`, background: col }} />
            </div>
            <span className="text-xs font-semibold">{v}%</span>
          </div>
        );
      },
    },
    { accessorKey: "recommendation_score", header: "Score", size: 70 },
    { accessorKey: "predicted_next_round", header: "Predicted", size: 85 },
    { accessorKey: "trend", header: "Trend", size: 90 },
  ], []);

  const filtered = useMemo(
    () => (chanceFilter === "All" ? rows : rows.filter((r) => r.chance === chanceFilter)),
    [rows, chanceFilter]
  );

  const table = useReactTable({
    data: filtered,
    columns,
    state: { sorting, globalFilter },
    onSortingChange: setSorting,
    onGlobalFilterChange: setGlobalFilter,
    getCoreRowModel: getCoreRowModel(),
    getSortedRowModel: getSortedRowModel(),
    getFilteredRowModel: getFilteredRowModel(),
    getPaginationRowModel: getPaginationRowModel(),
    initialState: { pagination: { pageSize: 15 } },
  });

  return (
    <div className="card animate-fade-in">
      <div className="mb-4 flex flex-wrap items-center gap-3">
        <div className="relative flex-1 min-w-[220px]">
          <Search size={15} className="absolute left-3 top-1/2 -translate-y-1/2 text-slate-400" />
          <input className="input pl-9" placeholder="Search college, branch, city…"
            value={globalFilter} onChange={(e) => setGlobalFilter(e.target.value)} />
        </div>
        <select className="input max-w-[160px]" value={chanceFilter} onChange={(e) => setChanceFilter(e.target.value)}>
          {["All", "Very Safe", "Safe", "Moderate", "Risky", "Dream"].map((c) => <option key={c}>{c}</option>)}
        </select>
        <span className="text-sm" style={{ color: "var(--muted)" }}>{filtered.length} results</span>
      </div>

      <div className="overflow-x-auto rounded-lg border" style={{ borderColor: "var(--border)" }}>
        <table className="w-full text-sm">
          <thead className="bg-slate-50 dark:bg-slate-800/60">
            {table.getHeaderGroups().map((hg) => (
              <tr key={hg.id}>
                {hg.headers.map((h) => (
                  <th key={h.id} className="px-3 py-2 text-left font-semibold whitespace-nowrap cursor-pointer select-none"
                    onClick={h.column.getToggleSortingHandler()}>
                    <span className="inline-flex items-center gap-1">
                      {flexRender(h.column.columnDef.header, h.getContext())}
                      {h.column.getCanSort() && <ArrowUpDown size={11} className="opacity-40" />}
                    </span>
                  </th>
                ))}
              </tr>
            ))}
          </thead>
          <tbody>
            {table.getRowModel().rows.map((r) => (
              <tr key={r.id} className="border-t hover:bg-brand-50/40 dark:hover:bg-brand-900/20"
                style={{ borderColor: "var(--border)" }}>
                {r.getVisibleCells().map((c) => (
                  <td key={c.id} className="px-3 py-2 whitespace-nowrap">
                    {flexRender(c.column.columnDef.cell ?? ((ctx) => ctx.getValue()), c.getContext())}
                  </td>
                ))}
              </tr>
            ))}
            {table.getRowModel().rows.length === 0 && (
              <tr><td colSpan={columns.length} className="px-3 py-10 text-center text-slate-400">No matches found</td></tr>
            )}
          </tbody>
        </table>
      </div>

      <div className="mt-4 flex items-center justify-between text-sm">
        <span style={{ color: "var(--muted)" }}>
          Page {table.getState().pagination.pageIndex + 1} of {table.getPageCount() || 1}
        </span>
        <div className="flex gap-2">
          <button className="btn-ghost" disabled={!table.getCanPreviousPage()} onClick={() => table.previousPage()}>Prev</button>
          <button className="btn-ghost" disabled={!table.getCanNextPage()} onClick={() => table.nextPage()}>Next</button>
        </div>
      </div>
    </div>
  );
}
