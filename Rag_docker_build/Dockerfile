# Use an official Python runtime as a parent image
FROM python:3.9-slim-buster

# Set the working directory in the container
WORKDIR /app

# Install system dependencies if any (e.g., for Memgraph client if it has C bindings)
# RUN apt-get update && apt-get install -y --no-install-recommends \
#     build-essential \
#     # Add other system dependencies if required by your Python libraries
#     && rm -rf /var/lib/apt/lists/*

# Copy the requirements.txt file into the container
COPY requirements.txt .

# Install any needed Python packages specified in requirements.txt
# Using --no-cache-dir to reduce image size and --upgrade-pip to ensure latest pip
RUN pip install --no-cache-dir --upgrade pip && \
    pip install --no-cache-dir -r requirements.txt

# Copy the rest of the application code into the container
COPY . .

# Cloud Run expects the application to listen on the PORT environment variable.
# By default, this is 8080.
ENV PORT=8080

# Expose the port the app runs on (informational, not strictly required by Cloud Run but good practice)
EXPOSE 8080

# Run the application using Uvicorn.
# Use shell form to allow environment variable expansion
CMD uvicorn main:app --host 0.0.0.0 --port $PORT