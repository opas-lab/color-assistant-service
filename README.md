# Assistant Service

## Feature Introduction

1. **Personal Assistant Agent Conversation**  
Chat with your dedicated personal assistant via natural language to handle task coordination, answer queries, and execute commands.  
2. **Cross-Agent Social Collaboration**  
Connect with friends’ personal assistants directly: sync schedules, coordinate events, or share preferences through agents.  
3. **Built-in Utility Tools**  
Prepackaged tools for daily needs: location tracking, web search, text-to-image generation, etc.  
4. **Calendar Management**  
Query or add calendar events.
5. **Contact Management**  
Query contact information and make calls.  
6. **Emergency Call**  
Contact family doctors or emergency contacts in critical situations.

## Service Overview
- **Server-side Framework**: FastAPI  
- **Agent Framework**: LangGraph  
- **Python Version**: Python 3.12+, as streaming output may have issues with Python 3.10  
- **Database**: PostgreSQL  


## Quick Start

### 1. Modify Configuration in `config_template.yaml`
Complete the configuration information as follows:

1. Copy `config_template.yaml` and rename it to `config.yaml`.

2. For the `db` section, fill in your database connection details (e.g., PostgreSQL):  
   ```yaml
   db:
     uri: postgresql://{DB_USER}:{DB_PASSWORD}@{DB_HOST}:{DB_PORT}/{DB_NAME}  # Replace placeholders
     create_all: true
   ```
   > ⚠️ Note:  
   > - Please create your database first before proceeding.  
   > - Set `create_all: true` for the **first run** to create the required database tables automatically.

3. For the `llm` section, fill in the information of your LLM API:  
   ```yaml
   llm:
     api_base: https://your-llm-api-endpoint.com # Replace with your LLM API endpoint
     api_key: your-llm-api-key                   # Replace with your API key
     model_id: gpt-4o                            # Replace with your model identifier (e.g., gpt-4o, qwen-max)
     temperature: 0.00001                        # Reference value: 0.0~0.1 (low randomness, suitable for precise output)
     max_steps: 5                                # Reference value: 3~10 (maximum tool calls/thinking steps to avoid infinite loops)
   ```

4. Ensure the `store service` and `social service` are running on their designated ports.  


### 2. Install Dependencies

1. Taking Anaconda as an example: Open the terminal, navigate to the `assistant-service` directory, and create a Conda environment named `assistant-env` with `Python 3.13`:  
   ```bash
   conda create -n assistant-env python=3.13 -y
   ```

2. Activate the environment:  
   ```bash
   conda activate assistant-env
   ```

3. Install dependencies:  
   ```bash
   pip install -r requirements.txt
   ```


### 3. Start the Service
```bash
uvicorn app:app --host 0.0.0.0 --port 5001
```
