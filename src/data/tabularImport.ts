export interface TabularPreview { headers: string[]; rows: Record<string, unknown>[]; totalRows: number; }
const MAX_FILE_BYTES = 15 * 1024 * 1024;
const MAX_IMPORT_ROWS = 50000;
const MAX_COLUMNS = 256;
const MAX_CELLS = 1_000_000;
const WORKBOOK_TIMEOUT_MS = 15_000;

function readWorkbook(bytes: ArrayBuffer): Promise<unknown[][]> {
  return new Promise((resolve,reject) => {
    const worker = new Worker(new URL('./tabularWorkbook.worker.ts',import.meta.url),{type:'module'});
    const finish = () => { clearTimeout(timer); worker.terminate(); };
    const timer = setTimeout(() => { finish(); reject(new Error('Workbook parsing timed out.')); },WORKBOOK_TIMEOUT_MS);
    worker.onmessage = e => { finish(); if(Array.isArray(e.data?.matrix))resolve(e.data.matrix);else reject(new Error(e.data?.error ?? 'Invalid workbook response.')); };
    worker.onerror = () => { finish(); reject(new Error('Workbook parsing failed.')); };
    worker.onmessageerror = () => { finish(); reject(new Error('Workbook response could not be decoded.')); };
    try { worker.postMessage(bytes,[bytes]); } catch(error) { finish(); reject(error); }
  });
}

function parseCsv(text: string): string[][] {
  const rows: string[][] = [];
  let row: string[] = [], cell = "", quoted = false, cells = 0;
  function pushCell() {
    if (row.length >= MAX_COLUMNS || ++cells > MAX_CELLS) throw new Error("CSV exceeds column or cell budget.");
    row.push(cell); cell = "";
  }
  function pushRow() {
    if (!row.some(value => value.trim() !== "")) return;
    if (rows.length >= MAX_IMPORT_ROWS + 1) throw new Error("CSV exceeds row budget.");
    rows.push(row);
  }
  for (let i = 0; i < text.length; i++) {
    const ch = text[i];
    if (quoted) {
      if (ch === '"' && text[i + 1] === '"') { cell += '"'; i++; }
      else if (ch === '"') quoted = false;
      else cell += ch;
    } else if (ch === '"') quoted = true;
    else if (ch === ",") { pushCell(); }
    else if (ch === "\n" || ch === "\r") {
      if (ch === "\r" && text[i + 1] === "\n") i++;
      pushCell();
      pushRow();
      row = [];
    } else cell += ch;
  }
  if (quoted) throw new Error("CSV में closing quote नहीं मिला।");
  pushCell();
  pushRow();
  return rows;
}

export async function readTabularFile(file: File): Promise<TabularPreview> {
  if (file.size > MAX_FILE_BYTES) throw new Error("File 15 MB से बड़ी है।");
  const ext = file.name.toLowerCase().split(".").pop();
  let matrix: unknown[][];
  if (ext === "csv") {
    const raw = await file.text();
    matrix = parseCsv(raw.replace(/^\uFEFF/, ""));
  } else if (ext === "xlsx" || ext === "xls") {
    const bytes = await file.arrayBuffer();
    matrix = await readWorkbook(bytes);
  } else throw new Error("केवल CSV, XLSX या XLS file स्वीकार है।");
  if (matrix.length > MAX_IMPORT_ROWS + 1 || matrix.some(row => row.length > MAX_COLUMNS) || matrix.reduce((n,row)=>n+row.length,0)>MAX_CELLS) throw new Error("Import exceeds row, column or cell budget.");
  if (matrix.length < 2) throw new Error("कम-से-कम header और एक data row जरूरी है।");
  const headers = (matrix[0] ?? []).map((v, i) => String(v ?? "").trim() || `column_${i + 1}`);
  if (headers.some(h=>["__proto__","constructor","prototype"].includes(h.toLowerCase()))) throw new Error("Unsafe column header.");
  if (new Set(headers).size !== headers.length) throw new Error("Duplicate column headers मिले।");
  const data = matrix.slice(1).filter(row => row.some(v => String(v ?? "").trim() !== ""));
  if (!data.length) throw new Error("File में कोई data row नहीं मिली।");
  if (data.length > MAX_IMPORT_ROWS) throw new Error("एक file में अधिकतम 50,000 rows स्वीकार हैं।");
  const rows = data.map(row => Object.fromEntries(headers.map((h, i) => [h, row[i] ?? ""])));
  return { headers, rows, totalRows: data.length };
}

export function validatePreview(preview: TabularPreview): string[] {
  const errors: string[] = [];
  if (!preview.headers.length) errors.push("Header row खाली है।");
  if (preview.totalRows === 0) errors.push("कोई data row नहीं है।");
  return errors;
}
