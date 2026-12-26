FROM python:3.11-slim
WORKDIR /app
COPY requirements.txt ./requirements.txt
RUN pip install --no-cache-dir -r requirements.txt
COPY server ./server
COPY store_kit/privacy_policy.html ./store_kit/privacy_policy.html
COPY app/src/main/assets ./app/src/main/assets
ENV HOST=0.0.0.0
ENV PORT=8765
EXPOSE 8765
CMD ["python", "server/roscon_online_server.py"]
