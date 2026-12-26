// Optional offline WASI launcher for the pinned YoWASP release. Run in a new work directory.
const fs=require("node:fs"),path=require("node:path"),crypto=require("node:crypto"),{WASI}=require("node:wasi");
const root=path.resolve(process.argv[2]),args=process.argv.slice(3);
function verified(name,want){
  const data=fs.readFileSync(path.join(root,name));
  if(crypto.createHash("sha256").update(data).digest("base64url")!==want)throw Error("hash mismatch: "+name);
  return data;
}
const blob=verified("nextpnr-ice40.wasm","qYSBVhA70iAsI0U6wqRn0iJrajE4en6usSejr3xsfMY");
if(args.includes("--up5k"))verified("share/ice40/chipdb-5k.bin","7z0WlA-tEss-tRBK3y_eTSo-QwOblU4wBonfrZwhRvI");
const wasi=new WASI({version:"preview1",args:["nextpnr-ice40",...args],env:{},preopens:{"/share":path.join(root,"share"),".":process.cwd()},returnOnExit:true});
const obj=new WebAssembly.Module(blob);
if(WebAssembly.Module.imports(obj).some(x=>x.module!=="wasi_snapshot_preview1"))throw Error("unexpected imports");
process.exitCode=wasi.start(new WebAssembly.Instance(obj,wasi.getImportObject()));
