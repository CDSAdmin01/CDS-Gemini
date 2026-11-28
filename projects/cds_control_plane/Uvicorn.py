import os
import sys
import uvicorn


def clear_console() -> None:
    """Clear the terminal/VS Code output console before starting Uvicorn."""
    try:
        os.system("cls" if os.name == "nt" else "clear")
    except Exception:
        pass
    sys.stdout.write("\033[2J\033[3J\033[H")
    sys.stdout.flush()


if __name__ == "__main__":
    clear_console()
    uvicorn.run("app.main:app", host="127.0.0.1", port=8000, reload=True)
