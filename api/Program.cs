var builder = WebApplication.CreateBuilder(args);
builder.Services.AddHttpClient("analytics", client =>
{
    client.BaseAddress = new Uri(builder.Configuration["AI_URL"] ?? "http://127.0.0.1:8200");
    client.Timeout = TimeSpan.FromSeconds(60);
});
builder.WebHost.ConfigureKestrel(options => options.Limits.MaxRequestBodySize = 8192);
var app = builder.Build();
app.UseDefaultFiles();
app.UseStaticFiles();
app.MapPost("/api/{operation}", async (string operation, HttpContext context, IHttpClientFactory clients) =>
{
    if (operation is not ("report" or "excel")) return Results.NotFound();
    if (!context.Request.HasJsonContentType()) return Results.StatusCode(415);
    try
    {
        using var input = new StreamContent(context.Request.Body);
        input.Headers.ContentType = new("application/json");
        using var reply = await clients.CreateClient("analytics")
            .PostAsync("/api/" + operation, input, context.RequestAborted);
        if (operation == "excel" && reply.IsSuccessStatusCode)
            return Results.File(await reply.Content.ReadAsByteArrayAsync(),
                "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet", "mercek.xlsx");
        return Results.Content(await reply.Content.ReadAsStringAsync(), "application/json",
            statusCode: (int)reply.StatusCode);
    }
    catch (Exception e) when (e is HttpRequestException or OperationCanceledException)
    {
        app.Logger.LogWarning(e, "Report service unavailable");
        return Results.StatusCode(503);
    }
});
app.Run();
