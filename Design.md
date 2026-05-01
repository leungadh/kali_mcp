# AI-Powered Penetration Testing Architecture Design

This plan outlines the architecture for a penetration testing demonstration using a **local LLM** via Ollama, a **Kali Linux** attacker instance on AWS running the MCP server, and a **Target Website** instance on AWS. 

By utilizing a local Ollama instance and an SSH tunnel for MCP tool execution, we ensure full control over the AI while offloading the heavy hacking tools to cloud infrastructure.

## Proposed Architecture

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

### 1. Local LLM via Ollama
We will use **Ollama** locally. Ollama provides an OpenAI-compatible endpoint (`http://localhost:11434/v1`).
- The dashboard will connect to this endpoint and use a local model (e.g., `llama3.1:8b` or `qwen3:4b`).
- The LLM runs on your local macOS hardware, ensuring privacy and offline capability for the reasoning engine.

### 2. AWS Kali Linux (MCP Server)
- Provision an EC2 instance using the official Kali Linux AMI.
- Install `mcp-kali-server` and ensure all desired Kali tools (nmap, gobuster, sqlmap) are present.
- **Connectivity:** The local MCP client (built into our new dashboard) will connect to Kali via SSH using an identity file (`.pem`). The command executed by the client will look like: 
  `ssh -i ~/.ssh/kali.pem kali@<KALI_AWS_IP> mcp-server`
  This allows the local LLM to interact with the remote `mcp-kali-server` over secure `stdio`.

### 3. AWS Target Website
- Provision a secondary EC2 instance (e.g., Ubuntu) in the same VPC.
- Install a vulnerable web app like DVWA (Damn Vulnerable Web App).
- Restrict its Security Group to *only* allow inbound traffic (HTTP/HTTPS) from the Kali Linux EC2's private IP. This ensures the target cannot be accessed or attacked from the public internet.

## Project Structure (`/Users/andy/Projects/anti-pentest/`)

We will build a brand new FastAPI backend in this directory to serve as the orchestrator.

### New Files to Create:
- `server.py`: FastAPI backend that handles UI serving, connection to Ollama, and the MCP client implementation (using `mcp` python package over SSH).
- `.env`: Environment configuration containing `AWS_KALI_IP`, `AWS_KALI_SSH_KEY_PATH`, and `OLLAMA_BASE_URL`.
- `requirements.txt`: Python dependencies (`fastapi`, `mcp`, `openai`, `uvicorn`, etc.).

## Verification Plan

### Automated/Manual Verification
1. Verify Ollama is running locally and reachable at `http://localhost:11434`.
2. Ensure SSH access to the Kali AWS instance works without a password prompt.
3. Start the FastAPI server locally and navigate to the dashboard.
4. Send a test prompt to the system: *"Perform a port scan on the target internal IP."*
5. Verify that the LLM understands the request, triggers the MCP tool call over SSH, the Kali EC2 runs `nmap`, and the output is successfully returned and parsed by the local LLM.
