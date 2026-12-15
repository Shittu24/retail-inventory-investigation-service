package com.ibrahimshittu.inventory.investigation;

import java.time.LocalDate;
import java.util.List;
import jakarta.validation.Valid;
import jakarta.validation.constraints.*;

/** Frozen simulation predictions. Model hashes are version identifiers. */
public record AnalyticsContextRequest(
        @NotBlank @Pattern(regexp = "[A-Za-z0-9_-]{1,100}") String runId,
        @NotBlank @Pattern(regexp = "[A-Za-z0-9_-]{1,64}") String storeId,
        @NotBlank @Pattern(regexp = "[A-Za-z0-9_-]{1,64}") String sku,
        @NotNull LocalDate asOf,
        @NotNull LocalDate trainingLabelsEnd,
        @NotBlank @Pattern(regexp = "[a-f0-9]{64}") String historySha256,
        @NotBlank @Pattern(regexp = "[a-f0-9]{64}") String artifactSha256,
        @NotNull @Valid Risk risk,
        @NotNull @Valid Forecast forecast) {

    public enum RiskCoverage { AVAILABLE, UNKNOWN }
    public enum ForecastCoverage { AVAILABLE, UNAVAILABLE }

    public record Risk(
            @NotNull RiskCoverage coverage,
            @Min(0) int completedCountsLast28Days,
            @NotBlank @Pattern(regexp = "[a-f0-9]{64}") String modelSha256,
            @NotNull LocalDate targetStart,
            @NotNull LocalDate targetEnd,
            Investigation.Priority riskClass,
            Double pLow, Double pMedium, Double pHigh) {}

    public record Forecast(
            @NotNull ForecastCoverage coverage,
            @NotBlank @Pattern(regexp = "[a-f0-9]{64}") String modelSha256,
            @NotNull @Size(max = 14) List<@NotNull @Valid ForecastDay> days) {}

    public record ForecastDay(
            @Min(1) @Max(14) int horizon,
            @NotNull LocalDate targetDate,
            @NotNull @DecimalMin("0") Double predictedUnits) {}
}
