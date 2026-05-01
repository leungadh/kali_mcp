# AI-Powered Penetration Testing Dashboard

This project is a demonstration of an AI-driven penetration testing environment. It orchestrates a local Large Language Model (LLM) through **Ollama** and connects it to an **AWS-hosted Kali Linux** instance over an SSH tunnel using the **Model Context Protocol (MCP)**. 

The web-based dashboard allows a user to interact with the AI in natural language, delegating penetration testing tasks which the AI then executes autonomously on the remote Kali infrastructure.

## Architecture

```mermaid
flowchart TD
    subgraph Local Machine [Local macOS Machine]
        GUI[Web Dashboard UI]
        Backend[MCP Client / FastAPI]
        Ollama[Local LLM - Ollama\nOpenAI-compatible API]
        
        GUI <-->|WebSocket/HTTP| Backend
        Backend <-->|Prompts & Tool Calls| Ollama
    end

    subgraph AWS VPC [AWS Cloud - Private Network]
        subgraph Attacker EC2 [Kali Linux EC2]
            MCP_Server[mcp-kali-server]
            Tools[Nmap, Nikto, Metasploit]
            MCP_Server --> Tools
        end

        subgraph Target EC2 [Vulnerable Web Server]
            DVWA[DVWA / Metasploitable]
        end
        
        Tools -->|Exploitation Traffic| DVWA
    end

    Backend <-->|SSH tunnel - stdio| MCP_Server
```

### Components

1. **Local LLM via Ollama**: 
   - Provides the reasoning engine for the pentest (e.g., `qwen3:4b` or `llama3.1:8b`).
   - Ensures data privacy by keeping prompts and analysis on local hardware.
   
2. **FastAPI Dashboard**: 
   - Serves the chat UI and proxies requests to Ollama. 
   - Maintains an active SSH connection to the AWS Kali instance to relay MCP tool calls via `stdio`.

3. **Kali Linux (AWS)**: 
   - An EC2 instance running `mcp-kali-server`. 
   - Houses all the heavy penetration testing tools (nmap, gobuster, etc.) to perform the actual attacks over the cloud network.

4. **Target (AWS)**: 
   - An isolated EC2 instance running a vulnerable web application (like DVWA). 
   - Placed in the same VPC as the Kali instance, restricted from public internet access for safety.

---

## Prerequisites

- **Python 3.9+** installed locally.
- **Ollama** installed locally.
- An **AWS EC2 Key Pair (`.pem`)** to SSH into the Kali instance.
- The `mcp-kali-server` setup on your AWS Kali instance.

---

## Setup & Installation

### 1. Configure the Environment
Clone the repository and copy the environment template:
```bash
cp .env.example .env
```
Open `.env` and configure your settings:
- `OLLAMA_BASE_URL`: Usually `http://localhost:11434/v1`
- `OLLAMA_MODEL`: The local model you wish to use (e.g., `qwen3:4b`)
- `AWS_KALI_IP`: The public IP of your Kali EC2 instance.
- `AWS_KALI_USER`: The SSH user (usually `kali`).
- `AWS_KALI_SSH_KEY_PATH`: Absolute path to your `.pem` SSH key.

### 2. Install Dependencies
Set up a Python virtual environment and install the required packages:
```bash
python3 -m venv venv
source venv/bin/activate
pip install -r requirements.txt
```

### 3. Start Local LLM
Ensure Ollama is running and has the configured model downloaded:
```bash
ollama serve
ollama pull qwen3:4b
```

---

## Running the Demo

1. Start the FastAPI backend server:
```bash
uvicorn server:app --reload
```
*Note: Upon startup, the backend will attempt to establish the SSH connection to the Kali MCP server. Check the terminal logs to ensure it connected successfully.*

2. Open your web browser and navigate to:
```text
http://localhost:8000
```

3. **Hack!** Use the chat interface to issue commands to the AI. Example prompt: 
> *"Perform an nmap port scan on the target machine."*
