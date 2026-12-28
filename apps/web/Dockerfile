FROM node:24-slim
WORKDIR /app
COPY package.json package-lock.json ./
RUN npm ci
COPY . .
ENV NEXT_TELEMETRY_DISABLED=1
RUN npm run build
USER node
CMD ["npm", "start", "--", "--hostname", "0.0.0.0"]
