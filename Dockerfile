# Build the JAR inside Docker, so running the stack does not require a host JDK.
FROM eclipse-temurin:25-jdk-alpine AS build
WORKDIR /workspace

COPY .mvn/ .mvn/
COPY mvnw pom.xml ./
RUN chmod +x mvnw
COPY src/ src/

# Integration tests need Docker. CI runs them before this separate image build.
RUN ./mvnw --batch-mode --no-transfer-progress -DskipTests package

# Only the runtime and packaged application belong in the final image.
FROM eclipse-temurin:25-jre-alpine AS runtime
RUN addgroup -S -g 10001 app && adduser -S -D -H -u 10001 -G app app
WORKDIR /app
COPY --from=build --chown=app:app /workspace/target/retail-inventory-investigation-service-0.0.1-SNAPSHOT.jar app.jar

USER 10001:10001
EXPOSE 8080
ENTRYPOINT ["java", "-XX:MaxRAMPercentage=75.0", "-jar", "/app/app.jar"]
