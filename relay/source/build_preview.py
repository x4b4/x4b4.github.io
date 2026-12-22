"""Create a single-file, offline sample-only preview from the actual app and engine."""
import json,base64
from pathlib import Path
from relay.engine import KB,TICKETS,generate
from relay.evaluate import evaluate

ROOT=Path(__file__).resolve().parent
WEB=ROOT/"web"
def main():
    data={"tickets":{"tickets":TICKETS},"kb":{"articles":KB},"evaluation":evaluate(),"plans":[]}
    for t in TICKETS:
        key=t["title"]+"\n"+t["text"]
        data["plans"].append({"text":key,"priority":t["severity"],"result":generate(key,urgency=t["severity"])})
    payload=json.dumps(data,ensure_ascii=False).replace("</","<\\/")
    bridge="""const DEMO_DATA = %s;
window.fetch=async function(path,options={}){
    let value;
    if(path==='/api/tickets')value=DEMO_DATA.tickets;
    else if(path==='/api/kb')value=DEMO_DATA.kb;
    else if(path==='/api/evaluation')value=DEMO_DATA.evaluation;
    else if(path==='/api/analyze'){
        const obj=JSON.parse(options.body);
        const match=DEMO_DATA.plans.find(p=>p.text===obj.text&&p.priority===obj.urgency);
        if(!match||obj.mode!=='offline')return {ok:false,json:async()=>({error:'This single-file preview supports the 12 sample tickets only. Run the full Relay desktop app to analyze custom tickets or use a local AI model.'})};
        value=match.result;
    }else return {ok:false,json:async()=>({error:'Unavailable in offline preview.'})};
    return {ok:true,json:async()=>JSON.parse(JSON.stringify(value))};
};
""" % payload
    html=(WEB/"index.html").read_text()
    html=html.replace('<link rel="stylesheet" href="/style.css">','<style>'+(WEB/"style.css").read_text()+'</style>')
    html=html.replace('/icon.svg','data:image/svg+xml;base64,'+base64.b64encode((WEB/'icon.svg').read_bytes()).decode())
    html=html.replace('<script src="/app.js" defer></script>','')
    html=html.replace('Local workspace','Sample-only preview').replace('RELAY / PORTFOLIO PROTOTYPE','RELAY / OFFLINE PREVIEW')
    html=html.replace('A local copilot for turning messy support requests into grounded, reviewable next steps.','Interactive sample-only preview. The full desktop app supports custom tickets and optional local AI.')
    html=html.replace('<button id="newTicket" class="btn icon"','<button disabled id="newTicket" class="btn icon"')
    # The UI remains identical except sample input/engine editing is explicitly disabled.
    html=html.replace('<input id="title"','<input readonly id="title"').replace('<textarea id="description"','<textarea readonly id="description"').replace('<select id="urgency"','<select disabled id="urgency"').replace('<select id="mode"','<select disabled id="mode"')
    html=html.replace('</body>','<script>'+bridge+'\n'+(WEB/"app.js").read_text().replace("</","<\\/")+'</script></body>')
    output=ROOT/"docs"/"Relay-Interactive-Demo.html";output.write_text(html,encoding="utf-8");print(output)
if __name__=="__main__":main()
