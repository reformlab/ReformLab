// SPDX-License-Identifier: AGPL-3.0-or-later
// Copyright 2026 Lucas Vivier
/** Files to drop, or to choose. */

import { useId, useState, type ReactNode } from "react";
import { Upload } from "lucide-react";

import { t } from "@/language";
import { cn } from "@/lib/utils";

interface DropZoneProps {
  /** What the zone and its field are, for a screen reader. */
  label: string;
  field: string;
  /** What can be dropped: "Drop a CSV file here, or ". */
  children: ReactNode;
  /** The endings of the files, such as ".csv,.parquet". */
  accept: string;
  multiple?: boolean;
  className?: string;
  onFiles: (files: File[]) => void;
}

export function DropZone({ label, field, children, accept, multiple, className, onFiles }: DropZoneProps) {
  const [dragging, setDragging] = useState(false);
  const id = useId();
  return (
    <>
      <div
        className={cn(
          "flex flex-col items-center gap-3 rounded-lg border-2 border-dashed p-8 text-center transition-colors",
          dragging ? "border-blue-500 bg-blue-50" : "border-slate-300 bg-slate-50 hover:border-slate-400",
          className,
        )}
        onDragOver={(event) => { event.preventDefault(); setDragging(true); }}
        onDragLeave={() => { setDragging(false); }}
        onDrop={(event) => {
          event.preventDefault();
          setDragging(false);
          onFiles([...event.dataTransfer.files]);
        }}
        aria-label={label}
      >
        <Upload className="h-8 w-8 shrink-0 text-slate-400" />
        <p className="text-sm font-medium text-slate-700">
          {children}
          <button type="button" className="text-blue-600 underline hover:text-blue-700" onClick={() => { document.getElementById(id)?.click(); }}>
            {t.upload.chooseOne}
          </button>
        </p>
      </div>
      <input
        id={id}
        type="file"
        accept={accept}
        multiple={multiple}
        aria-label={field}
        className="hidden"
        onChange={(event) => {
          onFiles([...(event.target.files ?? [])]);
          event.target.value = ""; // the same file, corrected, can be chosen again
        }}
      />
    </>
  );
}
