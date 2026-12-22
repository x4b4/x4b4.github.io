"""Compare word matching with a real local model on tickets written in everyday words.
python -m relay.ai_check                  use the recommended installed model
python -m relay.ai_check --model gemma3:4b"""
import argparse, json, time
from .engine import DATA, generate
from .model import local_models, ollama_pick

def main():
    parser=argparse.ArgumentParser(); parser.add_argument("--model"); args=parser.parse_args()
    found=local_models(); name=args.model or found["default"]
    if name not in found["models"]: raise SystemExit("Start Ollama and install a model first, like: ollama pull qwen3:8b")
    cases=json.loads((DATA/"ai_cases.json").read_text(encoding="utf-8")); words=ai=0; spent=[]
    print("Model: "+name)
    for case in cases:
        plain=generate(case["text"])["sources"][0]["id"]
        start=time.time(); result=generate(case["text"],picker=lambda t,g:ollama_pick(t,g,model_name=name)); spent.append(time.time()-start)
        chosen=result["sources"][0]["id"]; right=chosen==case["expected"] and result["picked_by"]=="ai"
        words+=plain==case["expected"]; ai+=right
        print(("right " if right else "WRONG ")+case["expected"]+"  AI "+chosen+"  words "+plain+"  "+case["text"],flush=True)
    print("Right guide: AI %d of %d, word matching %d of %d. Typical wait: %.1f seconds."%(ai,len(cases),words,len(cases),sorted(spent)[len(spent)//2]))
    print("I wrote these tickets myself, so this compares the two methods. It isn't proof of how either would do on real tickets.")

if __name__=="__main__":main()
