const API_BASE = localStorage.getItem("phytosense_api_url") || ""; // Set to your deployed backend URL.
const $ = (id) => document.getElementById(id);
let plantFile = null, audioBlob = null, mediaRecorder = null, chunks = [], recordInterval = null, seconds = 0;

function toast(msg){const el=$("toast");el.textContent=msg;el.classList.add("show");setTimeout(()=>el.classList.remove("show"),3000)}
function setTab(tab){document.querySelectorAll(".tab").forEach(x=>{const active=x===tab;x.classList.toggle("active",active);x.setAttribute("aria-selected",String(active))});document.querySelectorAll(".panel").forEach(x=>x.classList.toggle("active",x.id===tab.dataset.panel))}
$("plantTab").addEventListener("click",()=>setTab($("plantTab")));
$("soundTab").addEventListener("click",()=>setTab($("soundTab")));

function setPlant(file){
  if(!file)return;
  if(!file.type.startsWith("image/")){toast("Please choose an image file.");return}
  plantFile=file;
  $("plantPreview").src=URL.createObjectURL(file);
  $("plantPreviewWrap").classList.remove("hidden");
  $("analyzePlant").disabled=false;
}
$("plantCamera").addEventListener("change",e=>setPlant(e.target.files[0]));
$("plantFile").addEventListener("change",e=>setPlant(e.target.files[0]));
$("removePlant").addEventListener("click",()=>{plantFile=null;$("plantPreview").removeAttribute("src");$("plantPreviewWrap").classList.add("hidden");$("analyzePlant").disabled=true;$("plantCamera").value="";$("plantFile").value=""});

$("analyzePlant").addEventListener("click",async()=>{
  if(!plantFile)return;
  if(!API_BASE){showDemoNotice("plantResult","Plant photo received","Your photo is ready. Connect the PhytoSense AI backend and a validated crop-image model to generate a real diagnosis. This prototype does not guess a disease from the image.");return}
  const fd=new FormData();fd.append("image",plantFile);fd.append("crop",$("cropType").value);
  await sendAnalysis("/analyze-image",fd,"plantResult",$("analyzePlant"));
});

$("audioFile").addEventListener("change",e=>{
  const f=e.target.files[0];if(!f)return;
  if(!f.type.startsWith("audio/")){toast("Please choose an audio file.");return}
  audioBlob=f;$("audioName").textContent=f.name;$("audioName").classList.remove("hidden");
  $("audioPreview").src=URL.createObjectURL(f);$("audioPreview").classList.remove("hidden");$("analyzeSound").disabled=false;
});

$("recordBtn").addEventListener("click",async()=>{
  if(mediaRecorder && mediaRecorder.state==="recording"){mediaRecorder.stop();return}
  if(!navigator.mediaDevices?.getUserMedia || !window.MediaRecorder){toast("Audio recording is not supported in this browser. Try Chrome on HTTPS.");return}
  try{
    const stream=await navigator.mediaDevices.getUserMedia({audio:{echoCancellation:false,noiseSuppression:false,autoGainControl:false}});
    chunks=[];mediaRecorder=new MediaRecorder(stream);seconds=0;
    mediaRecorder.ondataavailable=e=>{if(e.data.size)chunks.push(e.data)};
    mediaRecorder.onstop=()=>{
      audioBlob=new Blob(chunks,{type:mediaRecorder.mimeType||"audio/webm"});
      $("audioPreview").src=URL.createObjectURL(audioBlob);$("audioPreview").classList.remove("hidden");
      $("audioName").textContent=`Field recording (${seconds}s)`;$("audioName").classList.remove("hidden");
      $("analyzeSound").disabled=false;$("recordBtn").textContent="Record again";
      $("recordState").textContent="Recording saved";$("recordTimer").textContent=`${seconds} seconds captured`;
      $("recordBox")?.classList.remove("recording");$("wave").style.display="none";
      stream.getTracks().forEach(t=>t.stop());clearInterval(recordInterval);
    };
    mediaRecorder.start();$("recordBtn").textContent="Stop recording";$("recordState").textContent="Listening…";
    $("recordTimer").textContent="00:00 / 00:20";$("recordBox")?.classList.add("recording");$("micOrb").classList.add("recording");$("wave").style.display="flex";
    recordInterval=setInterval(()=>{seconds++;$("recordTimer").textContent=`00:${String(seconds).padStart(2,"0")} / 00:20`;if(seconds>=20 && mediaRecorder.state==="recording")mediaRecorder.stop()},1000);
  }catch(err){toast("Microphone permission is needed to record audio.")}
});
$("analyzeSound").addEventListener("click",async()=>{
  if(!audioBlob)return;
  if(!API_BASE){showDemoNotice("soundResult","Audio recording received","Your recording is ready. Connect the PhytoSense AI backend and a validated insect-acoustic model to identify possible insect activity. This prototype does not guess an insect from the sound.");return}
  const fd=new FormData();fd.append("audio",audioBlob,"field-recording.webm");fd.append("crop",$("soundCrop").value);
  await sendAnalysis("/analyze-audio",fd,"soundResult",$("analyzeSound"));
});

function showDemoNotice(target,title,message){
  const el=$(target);el.classList.remove("hidden");
  el.innerHTML=`<span class="result-label">INPUT CAPTURED • MODEL NOT CONNECTED</span><h3>${title}</h3><p>${message}</p><p><b>Next step:</b> Deploy the backend and connect trained image/audio models before using this for crop decisions.</p>`;
}
async function sendAnalysis(path,form,target,button){
  button.disabled=true;button.textContent="Analyzing…";
  const el=$(target);el.classList.remove("hidden");el.innerHTML="<p>Sending your sample securely to the analysis service…</p>";
  try{
    const res=await fetch(API_BASE.replace(/\/$/,"")+path,{method:"POST",body:form});
    const data=await res.json();if(!res.ok)throw new Error(data.detail||"Analysis service error");
    renderResult(el,data);
  }catch(e){el.innerHTML=`<span class="result-label">ANALYSIS UNAVAILABLE</span><h3>Could not complete scan</h3><p>${escapeHtml(e.message)}. Check your backend URL and try again.</p>`}
  finally{button.disabled=false;button.innerHTML=path.includes("image")?'Analyze plant <span>→</span>':'Analyze insect sound <span>→</span>'}
}
function renderResult(el,d){
  const list=(arr)=>arr?.length?`<ul>${arr.map(x=>`<li>${escapeHtml(x)}</li>`).join("")}</ul>`:"";
  const confidence=Number.isFinite(Number(d.confidence))?Math.round(Number(d.confidence)*100):null;
  el.innerHTML=`
    <span class="result-label">${escapeHtml(d.status||"AI SCREENING RESULT")}</span>
    <h3>${escapeHtml(d.title||"Analysis complete")}</h3>
    <p>${escapeHtml(d.summary||"No summary returned.")}</p>
    ${confidence!==null?`<div class="confidence-line"><b>Estimated screening confidence:</b> ${confidence}%<br><small>${escapeHtml(d.confidence_note||"Not a calibrated probability.")}</small></div>`:""}
    ${d.possible_causes?.length?`<div class="result-section"><b>Possible causes</b>${list(d.possible_causes)}</div>`:""}
    ${d.visual_or_audio_evidence?.length?`<div class="result-section"><b>Observed evidence</b>${list(d.visual_or_audio_evidence)}</div>`:""}
    ${d.recommendations?.length?`<div class="result-section"><b>Recommended next steps</b>${list(d.recommendations)}</div>`:""}
    ${d.follow_up_checks?.length?`<div class="result-section"><b>Follow-up checks</b>${list(d.follow_up_checks)}</div>`:""}
    <p class="hint">${escapeHtml(d.disclaimer||"AI screening only. Confirm important crop-health decisions with an agricultural expert.")}</p>`;
}
function escapeHtml(s){return String(s).replace(/[&<>"']/g,c=>({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"}[c]))}

// Cloud backend configuration. The Gemini secret is never placed in this frontend.
$("apiUrl").value=API_BASE;
$("settingsToggle").addEventListener("click",()=>{
  $("settingsBody").classList.toggle("hidden");
  $("settingsToggle").querySelector("span").textContent=$("settingsBody").classList.contains("hidden")?"＋":"−";
});
$("saveApiUrl").addEventListener("click",()=>{
  const value=$("apiUrl").value.trim().replace(/\/+$/,"");
  if(!/^https:\/\/[a-z0-9.-]+(?::\d+)?$/i.test(value)){toast("Enter your HTTPS Render backend URL.");return}
  localStorage.setItem("phytosense_api_url",value);API_BASE=value;
  $("connectionStatus").textContent="Backend URL saved on this device. Tap Test connection to check it.";
  toast("Backend URL saved.");
});
$("testApiUrl").addEventListener("click",async()=>{
  const value=$("apiUrl").value.trim().replace(/\/+$/,"");
  if(!value){toast("Enter the backend URL first.");return}
  $("connectionStatus").textContent="Checking cloud backend…";
  try{
    const response=await fetch(value+"/health");
    const data=await response.json();
    if(!response.ok)throw new Error("Backend health check failed");
    $("connectionStatus").textContent=data.cloud_ai_configured
      ?`Connected • ${data.provider} • ${data.model} • AI key configured`
      :`Backend online, but Gemini API key is missing in Render.`;
  }catch(e){$("connectionStatus").textContent="Could not connect. Check the URL and Render deployment."}
});
if("serviceWorker" in navigator && location.protocol.startsWith("http"))navigator.serviceWorker.register("./sw.js").catch(()=>{});
