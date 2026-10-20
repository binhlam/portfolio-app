# Build stage
FROM node:20-alpine as build

WORKDIR /app

# Install dependencies
COPY package*.json ./
RUN npm ci

# Copy source and build
COPY . .
RUN npm run build

# Serve stage
FROM nginx:alpine
COPY --from=build /app/dist /usr/share/nginx/html
COPY nginx.conf /etc/nginx/conf.d/default.conf
COPY request-timing.conf /etc/nginx/conf.d/00-request-timing.conf
RUN mkdir -p /var/log/portfolio
COPY docker-entrypoint-local-admin.sh /docker-entrypoint.d/40-local-admin.sh
RUN chmod 755 /docker-entrypoint.d/40-local-admin.sh

EXPOSE 80

CMD ["nginx", "-g", "daemon off;"]
