import sys
import json

question = sys.argv[1]
print(json.dumps({"answer": f"AdvisorStar Response: {question}"}))