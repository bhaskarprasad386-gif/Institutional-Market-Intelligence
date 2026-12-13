// Isolate workbook decompression and parsing from the UI thread.
import * as XLSX from "xlsx";
const MAX_ROWS=50001,MAX_COLUMNS=256,MAX_CELLS=1_000_000;
self.onmessage=(event:MessageEvent<ArrayBuffer>)=>{
  try{
    const workbook=XLSX.read(event.data,{type:"array",cellDates:true,cellFormula:false,cellHTML:false,cellStyles:false,sheets:0,sheetRows:MAX_ROWS+1});
    const first=workbook.SheetNames[0];
    if(!first)throw new Error("Workbook has no sheet.");
    const sheet=workbook.Sheets[first];
    if(!sheet?.["!ref"])throw new Error("Workbook has no data.");
    const range=XLSX.utils.decode_range(sheet["!fullref"]??sheet["!ref"]);
    const rows=range.e.r-range.s.r+1,cols=range.e.c-range.s.c+1;
    if(rows>MAX_ROWS||cols>MAX_COLUMNS||rows*cols>MAX_CELLS||rows<1||cols<1)throw new Error("Workbook exceeds import dimensions.");
    const matrix=XLSX.utils.sheet_to_json<unknown[]>(sheet,{header:1,raw:true,defval:"",blankrows:false});
    self.postMessage({matrix});
  }catch(error){self.postMessage({error:error instanceof Error?error.message:"Workbook parsing failed."});}
};
