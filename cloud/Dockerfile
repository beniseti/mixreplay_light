# Se construye desde la raíz del repositorio (necesita la página de revisión de la app):
#   docker build -f cloud/Dockerfile -t rkbx-cloud .
FROM python:3.12-slim
WORKDIR /srv
COPY cloud/pyproject.toml cloud/pyproject.toml
COPY cloud/rkbx_cloud cloud/rkbx_cloud
RUN pip install --no-cache-dir ./cloud
COPY src/rkbx_practice/review/review.html src/rkbx_practice/review/review.en.json \
     src/rkbx_practice/review/booth.js src/rkbx_practice/review/summary.js src/rkbx_practice/review/video.js /srv/
# Mixlight (/mixlight): páginas, CSS, JS, fuentes y Three.js compartidos con el PC, y los planos DIY
# (solo los archivos que enlazan; lista en rkbx_cloud/web/mixlight_diy.json)
COPY src/rkbx_lights/web /srv/mixlight_web
# Demo «pon luces a tu sesión» (/mixlight/prueba/): el mismo análisis y generador de efectos que la app
COPY src/rkbx_practice /srv/src/rkbx_practice
COPY src/rkbx_lights /srv/src/rkbx_lights
COPY docs/luces/esquema_luces.png docs/luces/placa_luces.png docs/luces/placa_luces_t2.png /srv/docs/
COPY docs/luces/pcb/mixreplay_luces_gerbers.zip docs/luces/pcb/pcb_luces_top.png docs/luces/pcb/pcb_luces_bottom.png /srv/docs/pcb/
ENV REVIEW_HTML=/srv/review.html OFFSETS_DIR=/srv/offsets PYTHONUNBUFFERED=1 \
    MIXLIGHT_WEB_DIR=/srv/mixlight_web MIXLIGHT_DOCS_DIR=/srv/docs LIGHTS_SRC_DIR=/srv/src
RUN useradd --create-home app
# Punto de partida; luego el servidor los baja solo de GitHub (OFFSETS_SYNC_MINUTES), por eso es del usuario app
COPY --chown=app:app data/offsets /srv/offsets
RUN mkdir -p /srv/offset_submissions && chown app:app /srv/offset_submissions
ENV OFFSET_SUBMISSIONS_DIR=/srv/offset_submissions
USER app
EXPOSE 8000
CMD ["python", "-m", "rkbx_cloud", "serve", "--host", "0.0.0.0", "--port", "8000"]
