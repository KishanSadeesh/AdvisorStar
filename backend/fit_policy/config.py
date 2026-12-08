import os
from pathlib import Path
from dotenv import load_dotenv
from langgraph.checkpoint.memory import MemorySaver

load_dotenv()

_THIS_DIR = Path(__file__).resolve().parent
_BACKEND_DIR = _THIS_DIR.parent

if (_BACKEND_DIR / "knowledge").exists():
    KNOWLEDGE_DIR = _BACKEND_DIR / "knowledge"
elif (Path.cwd() / "knowledge").exists():
    KNOWLEDGE_DIR = Path.cwd() / "knowledge"
elif (Path.cwd() / "backend" / "knowledge").exists():
    KNOWLEDGE_DIR = Path.cwd() / "backend" / "knowledge"
else:
    raise FileNotFoundError("Could not locate backend/knowledge directory.")


def get_llm():
    if os.getenv("OPENAI_API_KEY"):
        from langchain_openai import ChatOpenAI
        return ChatOpenAI(model=os.getenv("OPENAI_MODEL", "gpt-4o-mini"), temperature=0)
    if os.getenv("GOOGLE_API_KEY"):
        from langchain_google_genai import ChatGoogleGenerativeAI
        return ChatGoogleGenerativeAI(model=os.getenv("GEMINI_MODEL", "gemini-2.0-flash"), temperature=0)
    return None


LLM = get_llm()


def get_checkpointer():
    use_postgres = os.getenv("USE_POSTGRES", "false").lower() == "true"
    postgres_uri = os.getenv("POSTGRES_URI")
    if use_postgres and postgres_uri:
        from langgraph.checkpoint.postgres import PostgresSaver
        cm = PostgresSaver.from_conn_string(postgres_uri)
        saver = cm.__enter__()
        saver.setup()
        return saver
    return MemorySaver()
