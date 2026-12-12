# Gemini Order Status Tool Calling

A small end-to-end example using Google's `google-genai` Python SDK and the Gemini API from Google AI Studio. The model chooses a tool and supplies arguments; the Python program runs the tool and returns its result to the model for a final answer. The order data is hardcoded and entirely fictional.

## 1. Get an API Key and Check the SDK

Create a Gemini API key in [Google AI Studio](https://aistudio.google.com/apikey). Select or create a project, create an API key, and keep it private. AI Studio offers a free tier for eligible models and accounts; availability and quotas depend on region and current Google terms.

After installing the requirements in Step 2, check the installed version and whether it exposes the Interactions API used in this example:

```powershell
python -m pip show google-genai
python -c "from importlib.metadata import version; from google import genai; c=genai.Client(api_key='version-check-only'); print('google-genai', version('google-genai')); print('Interactions API:', callable(getattr(getattr(c, 'interactions', None), 'create', None)))"
```

The second command should print `Interactions API: True`. If it prints `False`, upgrade the SDK with `python -m pip install --upgrade google-genai`. The script repeats this capability check before making an API request. This example uses the `client.interactions.create` API and a function-call step with `name`, `arguments`, and `id` fields.

## 2. Create and Configure the Project

The following PowerShell commands create the project folder, ignore `.env` before writing any key, create a virtual environment, and install the SDK:

```powershell
New-Item -ItemType Directory -Path gemini-order-tool
Set-Location gemini-order-tool
@'
.env
.venv/
__pycache__/
*.py[cod]
'@ | Set-Content .gitignore
py -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
python -m pip install --upgrade google-genai python-dotenv
Copy-Item .env.example .env
notepad .env
```

Put your key in `.env`:

```dotenv
GEMINI_API_KEY=your_actual_key_here
GEMINI_MODEL=gemini-3.6-flash
```

Replace `your_actual_key_here` with the key from AI Studio. `.env` is ignored by Git; do not commit it. The model variable is optional and can be changed to a model available to your AI Studio project that supports function calling.

For macOS/Linux, use `python3 -m venv .venv`, `source .venv/bin/activate`, and `cp .env.example .env`; add `.env` to `.gitignore` before creating `.env`.

## 3. Local Tool Functions

`lookup_order_status(order_id: str) -> dict` looks up six fictional orders, including `A123`, and returns the customer's email. `lookup_customer(email: str) -> dict` returns the fictional customer's name, membership tier, and account status. Both normalize input and return an explicit status for blank or unknown identifiers.

## 4. Tool Schema

`ORDER_STATUS_TOOL` and `CUSTOMER_TOOL` use the Interactions API function declaration shape: `type`, `name`, `description`, and typed object `parameters`. Both declarations are sent on each turn. The first request constrains tool choice to `lookup_order_status`; later turns let Gemini choose whether to call `lookup_customer` or answer.

## 5. Inspect the Raw Tool Call

Run the script as shown in Step 7. It prints each raw response JSON and extracts every function call's `name` and `arguments`. The first call should be `lookup_order_status` with `{"order_id": "A123"}`. After receiving that result and email, Gemini should call `lookup_customer` with the returned email. Exact output can vary.

## 6. Execute and Return the Tool Result

The script validates each requested tool and argument type, executes the matching local function, then sends its `function_result` with the matching call ID and JSON result. It carries each `previous_interaction_id` forward and repeats for up to four tool rounds. This lets Gemini use the order result's email as input to the customer lookup before writing the final answer.

## 7. Get and Verify the Final Answer

```powershell
python main.py
```

The program prints the final natural-language answer, the tool sequence, and a simple check for the order status, delivery date, customer name, and membership tier. This text check is not a general semantic evaluator. If `.env` does not provide `GEMINI_API_KEY`, the program exits with a setup message; it never prompts for or prints a key.

## 8. Initialize Git and Commit

The `.gitignore` is already in place. From the project folder:

```powershell
git init
git add .gitignore .env.example README.md main.py requirements.txt
git status --short
git commit -m "Add Gemini function calling example"
```

Confirm `.env` is absent from `git status` before committing. `.env.example` contains no secret and is safe to commit.

## Run the Local Lookup Without an API Call

```powershell
python -c "from main import lookup_order_status; print(lookup_order_status('A123')); print(lookup_order_status(' unknown ')); print(lookup_order_status(''))"
```

## How the Loop Works

1. The application sends the prompt and both tool schemas to Gemini, initially allowing only the order lookup.
2. Gemini returns a structured function call; it does not execute Python code.
3. The application runs `lookup_order_status` and sends its matching function result.
4. Gemini uses the returned email to request `lookup_customer`; the application runs it and returns that result too.
5. Gemini combines both results in a final answer.

See Google's [function-calling guide](https://aistudio.google.com/docs/function-calling) and [AI Studio API key page](https://aistudio.google.com/apikey) for provider documentation.