/**
 * What the "Import / Export" section of the details panel offers. Only entries
 * that work are listed; the section is not shown while there is none, and
 * comes back by itself with the first one.
 */

export interface ImportExportEntry {
  title: string;
  /** Font Awesome name, e.g. "fa-file-zipper". */
  icon: string;
  /** The entry's controls, as HTML. */
  render: () => string;
}

export const importExportEntries: ImportExportEntry[] = [];

export function renderImportExport(entries: ImportExportEntry[]): string {
  const rows = entries.map(
    (entry) => `
      <div class="details-iec-subhead"><i class="fas ${entry.icon}"></i> ${entry.title}</div>
      ${entry.render()}`,
  );
  return `<div class="details-iec">${rows.join("")}</div>`;
}
