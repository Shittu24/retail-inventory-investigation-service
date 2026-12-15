package com.ibrahimshittu.inventory.investigation;

import jakarta.validation.ConstraintViolationException;
import org.slf4j.Logger;
import org.slf4j.LoggerFactory;
import org.springframework.dao.DataAccessException;
import org.springframework.dao.DuplicateKeyException;
import org.springframework.http.HttpStatus;
import org.springframework.http.ProblemDetail;
import org.springframework.http.converter.HttpMessageNotReadableException;
import org.springframework.web.bind.MethodArgumentNotValidException;
import org.springframework.web.bind.annotation.ExceptionHandler;
import org.springframework.web.bind.annotation.RestControllerAdvice;
import org.springframework.web.method.annotation.HandlerMethodValidationException;
import org.springframework.web.method.annotation.MethodArgumentTypeMismatchException;

@RestControllerAdvice
public class ApiExceptionHandler {
    private static final Logger log = LoggerFactory.getLogger(ApiExceptionHandler.class);

    @ExceptionHandler(AiBriefingProvider.UnavailableException.class)
    ProblemDetail aiUnavailable() {
        return ProblemDetail.forStatusAndDetail(HttpStatus.SERVICE_UNAVAILABLE,
                "AI assistance is unavailable or not configured. Original evidence and workflow remain available.");
    }

    @ExceptionHandler(AiBriefingService.BusyException.class)
    ProblemDetail aiBusy() {
        return ProblemDetail.forStatusAndDetail(HttpStatus.TOO_MANY_REQUESTS,
                "AI request limit reached. Wait at least ten seconds before trying again.");
    }

    @ExceptionHandler(AnalyticsContextService.InvalidContextException.class)
    ProblemDetail invalidContext() {
        return ProblemDetail.forStatusAndDetail(HttpStatus.BAD_REQUEST,
                "Prediction context must match the Phase 2 run, position, dates, coverage and prediction contract.");
    }

    @ExceptionHandler(AnalyticsContextService.ContextConflictException.class)
    ProblemDetail conflictingContext() {
        return ProblemDetail.forStatusAndDetail(HttpStatus.CONFLICT,
                "Different context already exists for this issue date. Existing evidence was not overwritten.");
    }

    @ExceptionHandler(InvestigationService.NotFoundException.class)
    ProblemDetail notFound() {
        return ProblemDetail.forStatusAndDetail(HttpStatus.NOT_FOUND, "Investigation not found.");
    }

    @ExceptionHandler(InvestigationService.NoDiscrepancyException.class)
    ProblemDetail noDiscrepancy() {
        return ProblemDetail.forStatusAndDetail(HttpStatus.BAD_REQUEST,
                "Expected and counted quantities must differ.");
    }

    @ExceptionHandler(WorkflowService.WorkflowConflictException.class)
    ProblemDetail workflowConflict(WorkflowService.WorkflowConflictException exception) {
        return ProblemDetail.forStatusAndDetail(HttpStatus.CONFLICT, exception.getMessage());
    }

    @ExceptionHandler(com.ibrahimshittu.inventory.security.InvestigationAccess.InvalidAssigneeException.class)
    ProblemDetail invalidAssignee() {
        return ProblemDetail.forStatusAndDetail(HttpStatus.BAD_REQUEST,
                "Assignee must be an enabled associate account.");
    }

    @ExceptionHandler(org.springframework.security.access.AccessDeniedException.class)
    ProblemDetail forbidden() {
        return ProblemDetail.forStatusAndDetail(HttpStatus.FORBIDDEN,
                "You do not have permission to perform this action.");
    }

    @ExceptionHandler(DuplicateKeyException.class)
    ProblemDetail duplicate() {
        return ProblemDetail.forStatusAndDetail(HttpStatus.CONFLICT,
                "An investigation already exists for this source system, run and reconciliation.");
    }

    @ExceptionHandler({MethodArgumentNotValidException.class, HandlerMethodValidationException.class,
            ConstraintViolationException.class, HttpMessageNotReadableException.class,
            MethodArgumentTypeMismatchException.class})
    ProblemDetail invalidInput() {
        return ProblemDetail.forStatusAndDetail(HttpStatus.BAD_REQUEST,
                "Invalid request. Check required fields, identifiers, quantities, enum values and pagination bounds.");
    }

    @ExceptionHandler(DataAccessException.class)
    ProblemDetail databaseFailure(DataAccessException exception) {
        // Do not log request bodies or driver messages that may contain submitted values.
        log.error("Database operation failed: {}", exception.getClass().getSimpleName());
        return ProblemDetail.forStatusAndDetail(HttpStatus.SERVICE_UNAVAILABLE,
                "The investigation store is temporarily unavailable.");
    }
}
