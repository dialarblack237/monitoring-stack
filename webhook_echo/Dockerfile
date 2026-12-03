FROM python:3.13-slim
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
WORKDIR /srv
COPY webhook_echo /srv/webhook_echo
RUN useradd --system --uid 10002 echo
USER echo
EXPOSE 5001
CMD ["python", "-m", "webhook_echo.server"]
