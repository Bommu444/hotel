# Hotel Management
    export SECRET_KEY=$(openssl rand -hex 32) ADMIN_PASSWORD='choose-a-strong-one'
    docker compose up -d --build
Open http://localhost:5000. Staff login: admin@local.
- Hotels and prices are fictional samples. Put real photos in static/photos/<hotel id>.jpg, then rebuild.
- Payments are simulated. GST is a flat demo rate. HTTP only; add HTTPS before real use.
