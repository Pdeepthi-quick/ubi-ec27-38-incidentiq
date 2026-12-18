# Image for the React frontend, built in two stages.
# Build from the project folder: docker build -f frontend/Dockerfile .

# Stage 1: install the exact package versions and build static files.
FROM node:24-slim AS build
WORKDIR /app
COPY frontend/package.json frontend/package-lock.json ./
RUN npm ci
COPY frontend/ ./
# The API address the app calls, read at build time (see src/api.js).
# "/api" is forwarded to the api container by nginx.conf.
ARG VITE_API_BASE_URL=/api
ENV VITE_API_BASE_URL=$VITE_API_BASE_URL
RUN npm run build

# Stage 2: a small nginx image that serves those files. Node and the
# node_modules folder stay behind in stage 1, so the final image is small.
FROM nginx:stable-alpine
COPY frontend/nginx.conf /etc/nginx/conf.d/default.conf
COPY --from=build /app/dist /usr/share/nginx/html
EXPOSE 80
