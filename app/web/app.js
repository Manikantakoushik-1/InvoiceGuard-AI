"use strict";
const $ = id => document.getElementById(id);
const node = (tag, text) => {
  const el = document.createElement(tag);
  if (text !== undefined) el.textContent = text;
  return el;
};
const details = {vendor:"Supplier", supplier_id:"Supplier ID", invoice_number:"Invoice number",
  invoice_date_raw:"Invoice date", due_date_raw:"Due date", currency:"Currency"};
const totals = {subtotal:"Subtotal", tax:"Tax", total_printed:"Printed total"};
const keys = ["description", "quantity", "unit_price", "amount"];
let original, draft, lastCheck, zoom, revision = 0, timer, saved = false;
const payload = () => ({fields:draft, inspection_id:original.inspection_id});

async function request(url, body) {
  const opts = body instanceof FormData ? {body} :
    {headers:{"Content-Type":"application/json"},body:JSON.stringify(body)};
  const response = await fetch(url, {method:"POST", ...opts});
  const result = await response.json();
  if (!response.ok) throw new Error(typeof result.detail === "string" ? result.detail : "Review the entered fields and try again.");
  return result;
}
function status(level, title, messages) {
  $("result").className = level;
  $("result").replaceChildren(node("strong",title), ...messages.map(m=>node("div",m)));
}
function renderCheck(result) {
  lastCheck = result;
  const warnings = result.checks.map(c=>c.message);
  if (result.edited && result.can_record) {
    warnings.push("Checks pass on the edited draft. Compare it with the PDF before saving a reference.");
  } else if (result.edited) {
    warnings.push("Edited draft. Original values remain in the JSON export.");
  }
  const title = result.can_record && result.edited ? "Verify corrections" :
    {hold:"Hold for investigation",review:"Needs attention",clear:"Ready for clerk review"}[result.level];
  status(result.level, title, warnings.length ? warnings :
    ["Totals agree. No matching reference in the local ledger. Verify the source before approval."]);
  $("history").hidden = !result.resolved.length;
  $("prior").replaceChildren(...result.resolved.map(c=>node("div",c.message)));
  $("lineSum").textContent=result.lines_total ?? "Unavailable";
  $("formula").textContent = draft.items.some(item=>item.kind==="extra")
    ? "Subtotal + extra charges (" + (result.additional ?? "?") + ") + tax" : "Subtotal + tax";
  $("calc").textContent = result.calculated ?? "Unavailable";
  document.querySelectorAll(".warn").forEach(el=>el.classList.remove("warn"));
  for (const c of result.checks) $(c.key==="items"?"rows":"field-"+c.key)?.classList.add("warn");
  $("export").disabled = false;
  $("save").disabled = !result.can_record || saved;
  $("save").textContent = result.edited && result.can_record ? "Review & save" : "Save reference";
  $("help").textContent = result.can_record ? "Saves a local comparison reference only. No payment is issued." :
    "Saving is blocked while active checks need attention. You can still export this draft.";
}
function recheck() {
  const ticket = ++revision;
  clearTimeout(timer);
  $("save").disabled = $("export").disabled = true;
  $("history").hidden=true;
  $("lineSum").textContent = $("calc").textContent = "Checking…";
  $("formula").textContent="Checking totals";
  $("help").textContent="Wait for the latest checks before saving.";
  status("pending","Checking edits…",[]);
  timer = setTimeout(async()=>{
    try {
      const check = await request("/invoices/check",payload());
      if (ticket===revision) renderCheck(check);
    } catch(e) {
      if (ticket===revision) status("hold","Checks incomplete",[e.message]);
    }
  },240);
}
function inputFor(obj,key,title,baseline) {
  const input = node("input");
  input.value=obj[key]; input.maxLength=250;
  input.setAttribute("aria-label",title);
  input.autocomplete="off";
  input.placeholder="Missing";
  input.classList.toggle("edited", input.value!==baseline);
  input.oninput=()=>{
    obj[key]=input.value;
    input.classList.toggle("edited", input.value!==baseline);
    recheck();
  };
  return input;
}
function renderFields() {
  for(const [group,labels] of [["details",details],["totals",totals]]) {
    $(group).replaceChildren();
    for (const [key,title] of Object.entries(labels)){
      const label=node("label",title);
      const input=inputFor(draft,key,title,original.fields[key]);
      input.id="field-"+key;
      label.append(input); $(group).append(label);
    }
  }
  $("rows").replaceChildren();
  draft.items.forEach((row,i)=>{
    const el=node("div"); el.className="row";
    for(const key of keys) el.append(inputFor(row,key,"Line "+(i+1)+" "+key,original.fields.items[i]?.[key]));
    const remove=node("button","×");
    remove.setAttribute("aria-label","Remove line "+(i+1));
    remove.onclick=()=>{draft.items.splice(i,1); renderFields(); recheck();};
    el.append(remove); $("rows").append(el);
  });
  const fees = draft.items.flatMap((row,i)=>row.kind==="fee" || row.kind==="extra"
    ? ["Row "+(i+1)+(row.kind==="fee" ? " · Fee included in subtotal" : " · Extra charge after subtotal")] : []);
  $("feeInfo").hidden = !fees.length;
  $("feeInfo").replaceChildren(...fees.map(f=>node("div",f)));
  $("add").disabled=draft.items.length>=100;
}
function magnify(value){
  zoom=Math.max(65,Math.min(250,value));
  $("fit").textContent=zoom+"%"; $("paper").style.width=zoom+"%";
}
async function load(fileOrId) {
  const ticket=++revision; clearTimeout(timer);
  $("desk").hidden=true; $("notice").hidden=false;
  $("notice").textContent="Reading invoice and checking the local ledger…";
  saved=false;
  try{
    let file=fileOrId;
    if(typeof fileOrId==="string"){
      const res=await fetch("/examples/"+fileOrId+".pdf");
      if(!res.ok) throw new Error("Sample unavailable.");
      file=new File([await res.blob()],fileOrId+".pdf",{type:"application/pdf"});
    }
    if(file.size>10*1024*1024) throw new Error("Choose a PDF under 10 MB.");
    const form=new FormData();form.append("file",file);
    const data=await request("/invoices/inspect",form);
    if(ticket!==revision)return;
    $("history").open=false;
    document.querySelector(".fields").inert=false;
    original=data; draft=structuredClone(data.fields);
    $("name").textContent=file.name;
    $("method").textContent=data.method+" · 1 page";
    $("paper").src="data:image/png;base64,"+data.preview;
    $("stage").scrollTo(0,0); magnify(100);
    renderFields();renderCheck(data.review);
    $("desk").hidden=false; $("notice").hidden=true;
  }catch(e){
    if(ticket===revision) $("notice").textContent=e.message+" Choose another file or sample.";
  }
}
$("upload").onclick=()=>$("file").click();
$("file").onchange=()=>{
  const file=$("file").files[0];
  if(file){$("sample").selectedIndex=-1;load(file);}
  $("file").value="";
};
$("sample").onchange=()=>load($("sample").value);
$("plus").onclick=()=>magnify(zoom+25);
$("minus").onclick=()=>magnify(zoom-25);
$("fit").onclick=()=>magnify(100);
$("add").onclick=()=>{draft.items.push({kind:"item",...Object.fromEntries(keys.map(k=>[k,""]))});renderFields();recheck();};
$("reset").onclick=()=>{draft=structuredClone(original.fields);renderFields();recheck();};
function dialog(title,text,confirm=false){
  $("dt").textContent=title; $("body").textContent=text;
  $("confirm").hidden=!confirm; $("dialog").showModal();
}
$("close").onclick=()=>$("dialog").close();
$("textview").onclick=()=>dialog("Source text · "+original.method,original.text);
$("save").onclick=()=>{
  const lines=[draft.vendor,draft.supplier_id,draft.invoice_number,draft.currency+" "+draft.total_printed];
  const changes = [];
  for (const [k,label] of Object.entries({...details,...totals})) {
    if(original.fields[k]!==draft[k]) changes.push(label+" · "+(original.fields[k]||"blank")+" → "+draft[k]);
  }
  if (JSON.stringify(original.fields.items)!==JSON.stringify(draft.items)) {
    changes.push("Updated rows");
    for (const row of draft.items) changes.push(row.description+" · "+row.quantity+" × "+row.unit_price+" = "+row.amount);
  }
  $("confirm").textContent=lastCheck.edited ? "I verified these edits · Save" : "Confirm save";
  dialog(lastCheck.edited?"Verify changes against the PDF":"Save a local reference?",
    lines.join(" · ")+"\n\n"+(changes.length?changes.join("\n")+"\n\n":"")+
    "Check the supplier document first. Saving records a local reference only and cannot issue payment.",true);
};
$("confirm").onclick=async()=>{
  $("confirm").disabled=true;
  const ticket=revision;
  try {
    await request("/invoices/reference",{...payload(),confirm_edits:lastCheck.edited});
    if(ticket!==revision)return;
    saved=true; $("dialog").close();
    $("save").disabled=true;
    document.querySelector(".fields").inert=true;
    status("clear","Reference saved",["This snapshot is read-only. A future upload will match the local reference. No payment was issued."]);
    $("help").textContent="Export this snapshot or open another invoice.";
  }catch(e){
    if(ticket===revision){$("body").textContent=e.message; $("confirm").hidden=true;recheck();}
  }finally{$("confirm").disabled=false;}
};
$("export").onclick=()=>{
  const data={source_sha256:original.source_sha256,method:original.method,extracted:original.fields,
    initial_checks:original.review,reviewed:draft,current_checks:lastCheck,
    display_status:$("result").innerText,reference_saved:saved,
    resolved_warnings:lastCheck.resolved,authorized_for_payment:false};
  const url=URL.createObjectURL(new Blob([JSON.stringify(data,null,2)],{type:"application/json"}));
  const a=node("a"); a.href=url;a.download="invoice-review.json";a.click();
  setTimeout(()=>URL.revokeObjectURL(url),1500);
};
load("01");

// Optional guided screen capture. Only available from the local ?demo=1 URL.
if (new URLSearchParams(location.search).has("demo")) {
  $("record").hidden=false;
  $("record").onclick=async()=>{
    if(!navigator.mediaDevices?.getDisplayMedia || !window.MediaRecorder) {
      dialog("Recording unavailable","Use a desktop browser with tab recording support or your own screen recorder."); return;
    }
    if(!window.confirm("Choose THIS BROWSER TAB only. This silent tour shows fictional invoices for about 3 minutes. A video will download locally. Close private content before continuing.")) return;
    let stream, recorder;
    const chunks=[];
    try {
      stream=await navigator.mediaDevices.getDisplayMedia({video:{displaySurface:"browser"},audio:false,preferCurrentTab:true});
      const track=stream.getVideoTracks()[0];
      if(track.getSettings().displaySurface!=="browser") throw Error("Share only this browser tab.");
      recorder=new MediaRecorder(stream,{mimeType:"video/webm"});
      recorder.ondataavailable=e=>{if(e.data.size) chunks.push(e.data);};
      recorder.onstop=()=>{
        if(!chunks.length)return;
        const link=node("a");
        link.href=URL.createObjectURL(new Blob(chunks,{type:"video/webm"}));
        link.download="InvoiceGuard-screen.webm"; link.click();
        setTimeout(()=>URL.revokeObjectURL(link.href),30000);
      };
      $("record").hidden=true;document.querySelector("main").inert=true;
      const pause=ms=>new Promise(resolve=>setTimeout(resolve,ms));
      const scenes=[
        ["01","An accounts clerk needs to compare the source and the draft before entering payment details."],
        ["01","This PDF has selectable text. Both line amounts add to 100.00. Tax brings the total to 108.00."],
        ["02","Cedar Print Works uses INV-1042. The same number belongs to another supplier in the sample ledger."],
        ["03","Alder Office Supply and INV-1042 match a paid record. A balanced invoice can still be a duplicate."],
        ["04","E-73 is pending. A second copy could enter the payment queue before the first one is paid."],
        ["05","The printed total is 118.00. Subtotal plus tax is 108.00. Both numbers stay visible."],
        ["06","The invoice number is blank. The clerk cannot rule out a duplicate."],
        ["07","This scan has no text layer. Local Tesseract OCR reads the image. Every scan requires a human check."],
        ["08","A skewed scan has two ambiguous dates. Confirm the date convention before changing either field."],
        ["09","A separate setup fee adds 25.00 to the 100.00 service. It now appears as a second row and the subtotal reconciles."],
        ["10","Shipping appears after the subtotal. It is added once to the final amount."],
        ["11","A percentage fee has no printed dollar amount. The clerk must confirm it. The app does not guess."],
        ["01","The JSON export separates original values from edits and includes both sets of checks. It grants no payment authority."],
        ["01","These examples use a small fictional ledger. A real deployment needs the council’s payment history and access controls."]
      ];
      recorder.start(1000);
      for(const [id,caption] of scenes){
        if(track.readyState!=="live")break;
        $("sample").value=id;
        $("subtitle").hidden=false; $("subtitle").textContent=caption;
        if(id!==original?.demoSample){await load(id);if(original)original.demoSample=id;}
        if($("desk").hidden)throw Error($("notice").textContent);
        window.scrollTo(0,0);
        await pause(7900);
        window.scrollTo({top:document.body.scrollHeight,behavior:"smooth"});
        await pause(7600);
      }
    }catch(e){dialog("Recording stopped",e.message);}
    finally{
      if(recorder?.state==="recording")recorder.stop();
      stream?.getTracks().forEach(t=>t.stop());
      $("record").hidden=false; $("subtitle").hidden=true;
      document.querySelector("main").inert=false;window.scrollTo(0,0);
    }
  };
}
