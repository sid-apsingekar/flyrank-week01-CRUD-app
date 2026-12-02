from contextlib import asynccontextmanager
import os
import psycopg
from dotenv import load_dotenv
from fastapi import FastAPI, Header, HTTPException, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from pydantic import BaseModel
from supabase import Client, create_client

load_dotenv()
DATABASE_URL = os.getenv("DATABASE_URL", "")
SUPABASE_URL = os.getenv("SUPABASE_URL", "").strip()
SUPABASE_KEY = os.getenv("SUPABASE_KEY", "").strip()

if not SUPABASE_URL or not SUPABASE_KEY:
    raise RuntimeError("SUPABASE_URL and SUPABASE_KEY must be set in .env")

supabase: Client = create_client(SUPABASE_URL, SUPABASE_KEY)
print(f"Server running and connected to Supabase at {SUPABASE_URL}")


class ApiError(Exception):
    """Application error serialized as {'error': message}."""

    def __init__(self, status_code: int, message: str):
        self.status_code = status_code
        self.message = message


def get_connection():
    return psycopg.connect(DATABASE_URL)


def init_db():
    if not DATABASE_URL:
        return
    conn = get_connection()
    conn.execute("""
    CREATE TABLE IF NOT EXISTS tasks (
            id SERIAL PRIMARY KEY,
            title TEXT NOT NULL,
            done BOOLEAN NOT NULL DEFAULT FALSE
        )
    """)
    count = conn.execute("SELECT COUNT(*) FROM tasks").fetchone()[0]
    if count == 0:
        conn.execute("INSERT INTO tasks (title, done) VALUES (%s,%s)", ("Buy milk", False))
        conn.execute("INSERT INTO tasks (title, done) VALUES (%s,%s)", ("Walk the dog", False))
        conn.execute("INSERT INTO tasks (title, done) VALUES (%s,%s)", ("Finish assignment", False))
    conn.commit()
    conn.close()


@asynccontextmanager
async def lifespan(app: FastAPI):
    try:
        init_db()
    except Exception as exc:
        print(f"Warning: skipping init_db (database unavailable): {exc}")
    yield


app = FastAPI(
    title="Task & Auth API",
    description="FastAPI Task CRUD API backed by PostgreSQL with Supabase Auth.",
    version="2.0.0",
    lifespan=lifespan,
)


@app.exception_handler(ApiError)
async def api_error_handler(request: Request, exc: ApiError):
    return JSONResponse(status_code=exc.status_code, content={"error": exc.message})


@app.exception_handler(RequestValidationError)
async def validation_exception_handler(request: Request, exc: RequestValidationError):
    return JSONResponse(
        status_code=400,
        content={"error": "Invalid request body"},
    )


class TaskCreate(BaseModel):
    title: str


class TaskUpdate(BaseModel):
    title: str
    done: bool


class AuthRequest(BaseModel):
    email: str
    password: str


@app.get("/", summary="API Information", description="Returns basic information about the Task API, including its version and available endpoints.", tags=["System"])
def home():
    return {
        "name": "Task API",
        "version": "2.0",
        "endpoints": ["/tasks", "/auth/signup", "/auth/login", "/auth/logout", "/public/info", "/protected/profile"],
    }


@app.get("/health", summary="Health Check", description="Checks whether the API server is running and responding correctly.", tags=["System"])
def health():
    return {"status": "ok"}


@app.get("/tasks", summary="List All Tasks", description="Returns the complete list of tasks currently stored in database.", tags=["Tasks"])
def list_tasks():
    conn = get_connection()
    rows = conn.execute("SELECT * FROM tasks").fetchall()
    conn.close()
    return [{"id": r[0], "title": r[1], "done": r[2]} for r in rows]


@app.get("/tasks/{task_id}", summary="Get Task by ID", description="Retrieves a single task using its unique ID. Returns 404 if task does not exist.", tags=["Tasks"])
def get_task(task_id: int):
    conn = get_connection()
    row = conn.execute("SELECT * FROM tasks WHERE id = %s", (task_id,)).fetchone()
    conn.close()
    if row is None:
        raise HTTPException(status_code=404, detail=f"Task {task_id} not found")
    return {"id": row[0], "title": row[1], "done": row[2]}


@app.post("/tasks", status_code=201, summary="Create a New Task", description="Create a new task with the provided title. The task is assigned a unique ID and is marked as incomplete by default.", tags=["Tasks"])
def create_task(task: TaskCreate):
    if not task.title.strip():
        raise HTTPException(status_code=400, detail="Title is required")

    conn = get_connection()
    row = conn.execute(
        "INSERT INTO tasks (title,done) VALUES (%s,%s) RETURNING id, title,done",
        (task.title, False),
    ).fetchone()
    conn.commit()
    conn.close()
    return {"id": row[0], "title": row[1], "done": row[2]}


@app.put("/tasks/{task_id}", summary="Update a Task", description="Updates an existing task's title and completion status. Returns 404 if the task does not exist.", tags=["Tasks"])
def update_task(task_id: int, task: TaskUpdate):
    if not task.title.strip():
        raise HTTPException(status_code=400, detail="Title is required")

    conn = get_connection()
    row = conn.execute(
        "UPDATE tasks SET title=%s, done=%s WHERE id = %s RETURNING id, title, done",
        (task.title, task.done, task_id),
    ).fetchone()
    conn.commit()
    conn.close()
    if row is None:
        raise HTTPException(status_code=404, detail=f"Task {task_id} not found")
    return {"id": row[0], "title": row[1], "done": row[2]}


@app.delete("/tasks/{task_id}", status_code=204, summary="Delete a Task", description="Deletes a task by its ID. Returns 204 on successful deletion or 404 if the task is not found.", tags=["Tasks"])
def delete_task(task_id: int):
    conn = get_connection()
    row = conn.execute("DELETE FROM tasks WHERE id = %s RETURNING id", (task_id,)).fetchone()
    conn.commit()
    conn.close()
    if row is None:
        raise HTTPException(status_code=404, detail=f"Task {task_id} not found")
    return


@app.post("/auth/signup", status_code=201, summary="Sign Up", description="Create a new user account via Supabase Auth.", tags=["Auth"])
def signup(payload: AuthRequest):
    email = payload.email.strip()
    password = payload.password.strip()
    if not email or not password:
        raise ApiError(400, "Email and password are required")

    try:
        result = supabase.auth.sign_up({"email": email, "password": password})
    except Exception as exc:
        raise ApiError(400, str(exc))

    if result.user is None:
        raise ApiError(400, "Unable to create user account")

    user_data = (
        result.user.model_dump(mode="json")
        if hasattr(result.user, "model_dump")
        else result.user
    )
    return JSONResponse(status_code=201, content={"user": user_data})


@app.post("/auth/login", summary="Log In", description="Authenticate an existing user and return an access token.", tags=["Auth"])
def login(payload: AuthRequest):
    email = payload.email.strip()
    password = payload.password.strip()
    if not email or not password:
        raise ApiError(400, "Email and password are required")

    try:
        result = supabase.auth.sign_in_with_password({
            "email": email,
            "password": password,
        })
    except Exception:
        raise ApiError(401, "Invalid login credentials")

    if result.session is None:
        raise ApiError(401, "Invalid login credentials")

    return {
        "access_token": result.session.access_token,
        "refresh_token": result.session.refresh_token,
        "token_type": "bearer",
    }


def _extract_bearer_token(authorization: str | None) -> str | None:
    """Extract token from an 'Authorization: Bearer <token>' header."""
    if not authorization:
        return None
    parts = authorization.split()
    if len(parts) != 2 or parts[0].lower() != "bearer" or not parts[1].strip():
        return None
    return parts[1].strip()


@app.get("/public/info", summary="Public Info", description="Public endpoint accessible without authentication.", tags=["Public"])
def public_info():
    return {"message": "Welcome stranger! This info is public."}


@app.get("/protected/profile", summary="Protected Profile", description="Verify Bearer token with Supabase Auth and return user metadata.", tags=["Protected"])
def protected_profile(authorization: str | None = Header(default=None)):
    token = _extract_bearer_token(authorization)
    if not token:
        raise ApiError(401, "Access token required")

    try:
        user_response = supabase.auth.get_user(token)
    except Exception:
        raise ApiError(401, "Invalid or expired token")

    if user_response is None or user_response.user is None:
        raise ApiError(401, "Invalid or expired token")

    user = user_response.user
    created_at = (
        user.created_at.isoformat()
        if hasattr(user.created_at, "isoformat")
        else user.created_at
    )
    return {
        "id": user.id,
        "email": user.email,
        "created_at": created_at,
    }
