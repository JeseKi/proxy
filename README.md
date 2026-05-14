# Configurable Proxy

A FastAPI-based HTTP proxy that forwards requests to a configurable target domain while logging all traffic for analysis.

## Features

- **Configurable Target Domain**: Set the destination domain via environment variables
- **Traffic Logging**: All requests and responses are logged to JSON files in the `logs` directory
- **Full HTTP Method Support**: Handles GET, POST, PUT, PATCH, DELETE, OPTIONS, and HEAD requests
- **Header Filtering**: Automatically filters hop-by-hop headers to prevent proxy issues
- **Request/Response Body Logging**: Logs both text and base64-encoded versions of request/response bodies
- **Performance Timing**: Measures and logs request duration in milliseconds
- **Error Handling**: Gracefully handles connection errors and logs them appropriately

## Requirements

- Python 3.8+
- FastAPI
- httpx
- Pydantic v2
- Pydantic Settings

## Installation

1. Clone the repository
2. Install dependencies:
   ```bash
   pip install -r requirements.txt
   ```

## Configuration

Create a `.env` file in the root directory with the following variable:

```env
target_domain=https://example.com
port=8000
```

The `target_domain` can be specified with or without the scheme (will default to https:// if not provided).

## Usage

Run the application:

```bash
python run.py
```

Or with uvicorn directly:

```bash
uvicorn main:app --reload --host 0.0.0.0 --port 8000
```

The proxy will listen on the configured port and forward all requests to the target domain.

## Traffic Logging

All traffic is logged to JSON files in the `logs` directory. Each log file is named with the timestamp of when the service was started (e.g., `20231201_143022.json`). Each log entry contains:

- Timestamp of the request
- Client information (IP and port)
- Request details (method, path, query, headers, body)
- Response details (status code, headers, body, duration)
- Error information (if any occurred during the request)

## License

MIT