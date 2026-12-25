FROM node:22-alpine AS ui
WORKDIR /src/web
COPY web/package*.json ./
RUN npm ci
COPY web/ ./
RUN npm run build

FROM mcr.microsoft.com/dotnet/sdk:9.0 AS publish
WORKDIR /src
COPY api/ .
COPY --from=ui /src/api/wwwroot/ ./wwwroot/
RUN dotnet publish -c Release -o /out

FROM mcr.microsoft.com/dotnet/aspnet:9.0
WORKDIR /app
COPY --from=publish /out/ .
USER app
ENTRYPOINT ["dotnet","Insight.dll"]
