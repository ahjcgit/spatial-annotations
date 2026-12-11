"use strict";
const {cases, arms, summary, sensitivity, cost} = STUDY;
const names = {"names-only":"Target alone","front-only":"Front sheet","all-views":"Three sheets"};
const get = id => document.getElementById(id);
const element = (tag, text) => {
  const node = document.createElement(tag);
  if (text !== undefined) node.textContent = text;
  return node;
};
function svgElement(tag, attrs) {
  const node = document.createElementNS("http://www.w3.org/2000/svg",tag);
  for (const [key,value] of Object.entries(attrs)) node.setAttribute(key,value);
  return node;
}
function drawBox(svg, box, label, reference) {
  const [x,y,right,bottom] = box;
  const color = reference ? "#a7ffdd" : "#ffcb87";
  const attrs = {x, y, width:right-x, height:bottom-y, fill:"none",stroke:color,"stroke-width":3};
  if (reference) attrs["stroke-dasharray"]="9 5";
  svg.append(svgElement("rect",attrs));
  const text=svgElement("text",{x:reference ? x+2 : right-2, y:reference ? Math.max(20,y-4) : Math.min(632,bottom-4),
    "text-anchor":reference?"start":"end",fill:color,stroke:"#101923","stroke-width":4,"paint-order":"stroke","font-size":22,"font-weight":700});
  text.textContent = label;
  svg.append(text);
}
function plate(key,arm,showRef,showPred) {
  const c=cases[key], run=c.runs[arm], scene=c.split==="scenes";
  const panel=element("div"); panel.className="plate";
  const title=element("div",names[arm]); title.className="platehead";
  const frame=element("div"); frame.className="frame";
  const photo=element("img"); photo.src="photos/"+key+".jpg"; photo.alt=(scene?"Full scene ":"Focal row ")+key.slice(-2)+" with drive annotations";
  const svg=svgElement("svg",{viewBox:"0 0 "+c.size.join(" "),"aria-hidden":"true"});
  const refs=scene?c.truth.refs:[{box:c.truth.box,truth:c.truth.body==="none"?"empty":c.truth.body}];
  if(showRef) refs.forEach(r=>drawBox(svg,r.box,r.truth,true));
  if(showPred) run.preds.forEach(p=>drawBox(svg,p.box,p.alias,false));
  frame.append(photo,svg);
  const s=run.scores;
  const text=scene?s.matched+"/"+s.targets+" located · "+s.correct_id_and_note+" correct overlay"+(s.correct_id_and_note===1?"":"s"):
    (s.correct_focal_action?"Correct focal action":"Incorrect focal action")+" · "+(s.located_present?"focal drive located":s.present?"focal drive missed":s.empty_correct?"empty region clear":"box on empty region");
  const info=element("p",text);info.className="plateinfo";
  panel.append(title,frame,info);
  return panel;
}
function drawBars(){
  const threshold=get("threshold").value;
  const results=arms.map(arm=>{
    const row=element("div");row.className="barrow";
    const name=element("span",names[arm]);name.className="barname";
    const tracks=element("div");tracks.className="tracks";tracks.setAttribute("aria-hidden","true");
    const values=element("div");values.className="vals";
    const {matched,correct}=sensitivity[arm][threshold];
    for(const [count,kind,metric] of [[matched,"loc","located"],[correct,"joint","correct overlays"]]){
      const rail=element("div");rail.className="rail";
      const bar=element("span");bar.className="bar "+kind;bar.style.width=(100*count/18)+"%";
      rail.append(bar);tracks.append(rail);
      const value=element("span",count+"/18");value.setAttribute("aria-label",count+" of 18 "+metric);values.append(value);
    }
    row.append(name,tracks,values);return row;
  });
  get("bars").replaceChildren(...results);
}
function addTableRow(id,arm,values){
  const row=element("tr"), heading=element("th",names[arm]);heading.scope="row";
  row.append(heading,...values.map(x=>element("td",x)));get(id).append(row);
}
function evidence(key,arm){
  const run=cases[key].runs[arm],panel=element("div");
  panel.append(element("h3",names[arm]),element("p",run.preds.length+" predicted boxes · "+run.sec.toFixed(1)+" seconds"));
  if(run.preds.length){
    const list=element("ul");
    for(const p of run.preds){
      const li=element("li");
      li.append(element("strong","Drive "+p.alias+" · "+(p.display_label??"no note")),document.createTextNode(" — "+p.cue+". "+p.decision_reason));
      list.append(li);
    }
    panel.append(list);
  }
  const link=element("a","Open archived reply");link.href="https://github.com/ahjcgit/spatial-annotations/blob/171134f50b52c6845287465fb03acf042fefa116/experiments/qwen-trace/full-run/events/"+run.id+".json";
  panel.append(link);
  return panel;
}
function renderInspector(){
  const key=get("photo").value,conditions=[get("left").value,get("right").value], c=cases[key];
  get("viewer").replaceChildren(...conditions.map(a=>plate(key,a,get("truth").checked,get("pred").checked)));
  get("details").replaceChildren(...conditions.map(a=>evidence(key,a)));
  const reference=c.split==="scenes"?"Annotated drives "+c.truth.refs.map(r=>r.truth).join(", "):
    (c.truth.body==="none"?"Empty focal position":"Focal drive "+c.truth.body)+" · "+c.truth.condition;
  get("result").textContent=key+" · "+reference+" · Official overlap cutoff 0.50";
}
for(const arm of arms){
  const s=summary.find(s=>s.arm===arm&&s.split==="rows");
  addTableRow("rows",arm,[s.located_present+"/"+s.present,s.present_correct_id_and_note+"/"+s.present,s.empty_correct+"/"+s.empty,s.correct_focal_action+"/"+s.attempts]);
  const c=cost[arm];addTableRow("cost",arm,[c.sec.toFixed(2)+" s",c.input.toLocaleString(),c.output.toLocaleString()]);
  for(const id of ["left","right"]) get(id).add(new Option(names[arm],arm));
}
for(const c of Object.values(cases)) get("photo").add(new Option(c.split==="scenes"?"Scene "+c.id.slice(-2):"Row "+c.id.slice(-2)+" · "+c.truth.condition,c.id));
get("left").value="names-only";get("right").value="all-views";get("photo").value="scene03";
for(const id of ["photo","left","right","truth","pred"])get(id).addEventListener("change",renderInspector);
get("threshold").addEventListener("change",drawBars);
get("prompt").textContent=STUDY.prompt;
get("lead-pair").append(plate("scene03","names-only",true,true),plate("scene03","all-views",true,true));
drawBars();renderInspector();
