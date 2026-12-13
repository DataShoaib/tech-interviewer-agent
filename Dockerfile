# Tech Interviewer Agent — container image for AWS (EC2 / ECS / Lightsail)
# or any Docker host.
#
# Build:  docker build -t tech-interviewer-agent .
# Run:    docker run -p 8000:8000 \
#           -e DATABASE_URL="<your Render Postgres External URL>" \
#           -e GROQ_API_KEY="<optional, enables LLM grading>" \
#           tech-interviewer-agent
#
# DATABASE_URL is REQUIRED (the app is PostgreSQL-only) and is passed
# at run time only — never bake it into the image. Without it the
# container exits immediately with instructions for setting it.

FROM python:3.12-slim

# Runtimes for the coding round: Python (built in), JavaScript, C++.
RUN apt-get update \
    && apt-get install -y --no-install-recommends nodejs g++ \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app

# Dependencies first, so this layer is cached unless requirements change.
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY app ./app
COPY data ./data
COPY static ./static

# Hosting platforms inject PORT; default to 8000 for local Docker runs.
ENV PORT=8000
EXPOSE 8000

# --factory: uvicorn calls create_app() to build the app (which is
# also how tests inject a fake database).
CMD ["sh", "-c", "uvicorn app.main:create_app --factory --host 0.0.0.0 --port ${PORT:-8000}"]
