"""Build a genuinely interactive single-file web demo; no server or model needed."""
import json, base64
from pathlib import Path
from relay.engine import KB,TICKETS,DATA
from relay.browser_config import browser_config

ROOT=Path(__file__).resolve().parent
WEB=ROOT/"web"
def main():
    data={"tickets":{"tickets":TICKETS},"kb":{"articles":KB},"config":browser_config(),"cases":json.loads((DATA/"eval_cases.json").read_text(encoding="utf-8"))}
    payload=json.dumps(data,ensure_ascii=False).replace("</","<\\/")
    bridge="""const DEMO_DATA = %s;
const BROWSER_ENGINE = createBrowserEngine(DEMO_DATA.config);
window.fetch = async function(path, options={}) {
    try {
        let value;
        if(path==='/api/tickets')value=DEMO_DATA.tickets;
        else if(path==='/api/kb')value=DEMO_DATA.kb;
        else if(path==='/api/evaluation')value=BROWSER_ENGINE.evaluate(DEMO_DATA.cases);
        else if(path==='/api/models')value={available:false,models:[],default:'qwen2.5:3b'};
        else if(path==='/api/analyze'){
            const obj=JSON.parse(options.body);
            if(obj.mode!=='offline')throw Error('Local model mode is available in the desktop app. The browser demo uses offline retrieval.');
            value=BROWSER_ENGINE.generate(obj.text,obj.urgency);
        }else throw Error('Unavailable in the offline browser demo.');
        return {ok:true,json:async()=>JSON.parse(JSON.stringify(value))};
    } catch (err) {
        return {ok:false,json:async()=>({error:err.message||'Analysis failed.'})};
    }
};
""" % payload
    html=(WEB/"index.html").read_text()
    html=html.replace('<link rel="stylesheet" href="/style.css">','<style>'+(WEB/"style.css").read_text()+'</style>')
    html=html.replace('/icon.svg','data:image/svg+xml;base64,'+base64.b64encode((WEB/'icon.svg').read_bytes()).decode())
    html=html.replace('<script src="/app.js" defer></script>','').replace('<script src="/workspace.js" defer></script>','')
    html=html.replace('Local workspace','Browser demo').replace('Pick a sample or create a ticket, then analyze, review, and export.','Try any fictional ticket. The planner runs entirely in your browser; the desktop app adds optional Ollama AI.')
    html=html.replace('<select id="mode"','<select disabled id="mode"')
    html=html.replace('<p id="modeHelp">No model or API key required. Uses your local knowledge base and a deterministic planner.</p>','<p id="modeHelp">The browser demo uses a deterministic planner. Download the desktop app to run a local model.</p>')
    html=html.replace('</body>','<script>'+(ROOT/'relay/browser_engine.js').read_text()+'\n'+bridge+'\n'+(WEB/"workspace.js").read_text()+'\n'+(WEB/"app.js").read_text().replace("</","<\\/")+'</script></body>')
    output=ROOT/"docs"/"Relay-Interactive-Demo.html";output.write_text(html,encoding="utf-8");print(output)
if __name__=="__main__":main()
