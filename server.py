"""
AI Pentest Chatbot — FastAPI Backend
Proxies chat requests to local Ollama and connects to AWS Kali via MCP over SSH.
"""

import os
import json
from pathlib import Path
from typing import Optional, List, Dict, Any
from contextlib import asynccontextmanager

from dotenv import load_dotenv
from fastapi import FastAPI, Request
from fastapi.responses import HTMLResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles
from openai import AsyncOpenAI

from mcp.client.stdio import stdio_client, StdioServerParameters
from mcp.client.session import ClientSession

# ---------------------------------------------------------------------------
# Config
# ---------------------------------------------------------------------------

load_dotenv()

OLLAMA_BASE_URL = os.getenv("OLLAMA_BASE_URL", "http://localhost:11434/v1")
OLLAMA_MODEL = os.getenv("OLLAMA_MODEL", "qwen3:4b")
OLLAMA_API_KEY = os.getenv("OLLAMA_API_KEY", "ollama")  # Dummy key required by OpenAI client

AWS_KALI_IP = os.getenv("AWS_KALI_IP", "")
AWS_KALI_USER = os.getenv("AWS_KALI_USER", "kali")
AWS_KALI_SSH_KEY_PATH = os.getenv("AWS_KALI_SSH_KEY_PATH", "~/.ssh/kali-pentest.pem")

client = AsyncOpenAI(api_key=OLLAMA_API_KEY, base_url=OLLAMA_BASE_URL)

mcp_session: Optional[ClientSession] = None
mcp_context = None

# ---------------------------------------------------------------------------
# Lifespan: Manage MCP SSH Subprocess
# ---------------------------------------------------------------------------

@asynccontextmanager
async def lifespan(app: FastAPI):
    global mcp_session, mcp_context
    if AWS_KALI_IP:
        try:
            key_path = os.path.expanduser(AWS_KALI_SSH_KEY_PATH)
            server_params = StdioServerParameters(
                command="ssh",
                args=[
                    "-i", key_path,
                    "-o", "StrictHostKeyChecking=no",
                    f"{AWS_KALI_USER}@{AWS_KALI_IP}",
                    "mcp-server"
                ]
            )
            print(f"Connecting to MCP server via SSH: {AWS_KALI_USER}@{AWS_KALI_IP}")
            mcp_context = stdio_client(server_params)
            read, write = await mcp_context.__aenter__()
            mcp_session = ClientSession(read, write)
            await mcp_session.__aenter__()
            await mcp_session.initialize()
            print("MCP server initialized successfully.")
        except Exception as e:
            print(f"Failed to connect to MCP server: {e}")
    else:
        print("AWS_KALI_IP not set. MCP tools will not be available. Add it to .env to connect.")
    
    yield
    
    if mcp_session:
        await mcp_session.__aexit__(None, None, None)
    if mcp_context:
        await mcp_context.__aexit__(None, None, None)

# ---------------------------------------------------------------------------
# App
# ---------------------------------------------------------------------------

app = FastAPI(title="AI Pentest Chatbot", lifespan=lifespan)

static_dir = Path(__file__).parent / "static"
app.mount("/static", StaticFiles(directory=str(static_dir)), name="static")

@app.get("/", response_class=HTMLResponse)
async def root():
    """Serve the chat UI."""
    index_path = static_dir / "index.html"
    return HTMLResponse(content=index_path.read_text(encoding="utf-8"))

@app.get("/api/health")
async def health():
    return {
        "status": "ok", 
        "model": OLLAMA_MODEL, 
        "mcp_connected": mcp_session is not None
    }

async def fetch_mcp_tools() -> List[Dict[str, Any]]:
    if not mcp_session:
        return []
    
    try:
        mcp_tools_response = await mcp_session.list_tools()
        tools = []
        for tool in mcp_tools_response.tools:
            tools.append({
                "type": "function",
                "function": {
                    "name": tool.name,
                    "description": tool.description or "",
                    "parameters": tool.inputSchema
                }
            })
        return tools
    except Exception as e:
        print(f"Error fetching MCP tools: {e}")
        return []

@app.post("/api/chat")
async def chat(request: Request):
    body = await request.json()
    messages = body.get("messages", [])
    model = body.get("model", OLLAMA_MODEL)

    if not messages or messages[0].get("role") != "system":
        messages.insert(
            0,
            {
                "role": "system",
                "content": (
                    "You are a penetration testing AI assistant. You have access to tools on a remote Kali Linux machine. "
                    "Use them to perform security assessments and execute commands as requested by the user. "
                    "Answer clearly and concisely, using markdown."
                ),
            },
        )

    tools = await fetch_mcp_tools()

    async def generate():
        nonlocal messages
        try:
            while True:
                params = {
                    "model": model,
                    "messages": messages,
                    "stream": True,
                }
                if tools:
                    params["tools"] = tools

                stream = await client.chat.completions.create(**params)
                
                tool_calls_buffer = {}
                
                async for chunk in stream:
                    delta = chunk.choices[0].delta
                    
                    if delta.content:
                        yield f"data: {json.dumps({'content': delta.content})}\n\n"
                        
                    if delta.tool_calls:
                        for tc in delta.tool_calls:
                            if tc.index not in tool_calls_buffer:
                                tool_calls_buffer[tc.index] = {"id": tc.id, "name": tc.function.name, "arguments": ""}
                            if tc.function.arguments:
                                tool_calls_buffer[tc.index]["arguments"] += tc.function.arguments

                if not tool_calls_buffer:
                    break
                
                # Execute tool calls
                messages.append({
                    "role": "assistant",
                    "content": None,
                    "tool_calls": [
                        {
                            "id": tc["id"],
                            "type": "function",
                            "function": {
                                "name": tc["name"],
                                "arguments": tc["arguments"]
                            }
                        } for tc in tool_calls_buffer.values()
                    ]
                })

                for tc in tool_calls_buffer.values():
                    tool_name = tc["name"]
                    arguments = json.loads(tc["arguments"])
                    yield f"data: {json.dumps({'content': f'\\n> Executing tool: `{tool_name}`...\\n'})}\n\n"
                    
                    try:
                        result = await mcp_session.call_tool(tool_name, arguments)
                        output_text = "\\n".join([c.text for c in result.content if c.type == "text"])
                        
                        messages.append({
                            "role": "tool",
                            "tool_call_id": tc["id"],
                            "name": tool_name,
                            "content": output_text
                        })
                        yield f"data: {json.dumps({'content': f'\\n> Tool execution finished.\\n'})}\n\n"
                    except Exception as e:
                        messages.append({
                            "role": "tool",
                            "tool_call_id": tc["id"],
                            "name": tool_name,
                            "content": f"Error executing tool: {str(e)}"
                        })
                        yield f"data: {json.dumps({'content': f'\\n> Tool execution failed: {str(e)}\\n'})}\n\n"
                
                # Loop continues to send tool results to LLM

            yield f"data: {json.dumps({'done': True})}\n\n"

        except Exception as exc:
            yield f"data: {json.dumps({'error': str(exc)})}\n\n"

    return StreamingResponse(generate(), media_type="text/event-stream")
