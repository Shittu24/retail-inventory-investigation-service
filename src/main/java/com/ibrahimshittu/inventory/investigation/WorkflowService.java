package com.ibrahimshittu.inventory.investigation;

import com.ibrahimshittu.inventory.security.InvestigationAccess;
import java.util.List;
import java.util.UUID;
import org.springframework.stereotype.Service;
import org.springframework.transaction.annotation.Transactional;

@Service
public class WorkflowService {

    private final WorkflowRepository workflowRepository;
    private final InvestigationService investigationService;
    private final InvestigationAccess access;
    private final com.ibrahimshittu.inventory.notification.OutboxRepository outbox;

    public WorkflowService(WorkflowRepository workflowRepository, InvestigationService investigationService,
                           InvestigationAccess access,
                           com.ibrahimshittu.inventory.notification.OutboxRepository outbox) {
        this.workflowRepository = workflowRepository;
        this.investigationService = investigationService;
        this.access = access;
        this.outbox = outbox;
    }

    @Transactional
    public Investigation assign(UUID id, WorkflowRequests.Assignment request) {
        access.requireManager();
        access.requireKnownAssociate(request.assignee());
        Investigation investigation = lockAndFind(id);
        requireUnresolved(investigation);

        if (request.assignee().equals(investigation.assignee())) {
            throw new WorkflowConflictException("This person is already assigned.");
        }

        String previousAssignee = investigation.assignee() == null ? "unassigned" : investigation.assignee();
        workflowRepository.assign(id, request.assignee());
        workflowRepository.addEvent(id, "ASSIGNED", access.username(),
                "Assignment changed from " + previousAssignee + " to " + request.assignee());

        return investigationService.find(id);
    }

    @Transactional
    public Investigation start(UUID id, WorkflowRequests.Start request) {
        Investigation investigation = lockAndFind(id);

        if (investigation.status() != Investigation.Status.OPEN) {
            throw new WorkflowConflictException("Only an OPEN investigation can be started.");
        }

        if (investigation.assignee() == null) {
            throw new WorkflowConflictException("Assign someone before starting the investigation.");
        }

        workflowRepository.start(id);
        workflowRepository.addEvent(id, "STARTED", access.username(), "Status changed from OPEN to IN_PROGRESS");

        return investigationService.find(id);
    }

    @Transactional
    public Investigation resolve(UUID id, WorkflowRequests.Resolution request) {
        Investigation investigation = lockAndFind(id);

        if (investigation.status() != Investigation.Status.IN_PROGRESS) {
            throw new WorkflowConflictException("Only an IN_PROGRESS investigation can be resolved.");
        }

        String resolution = request.resolution().strip();
        workflowRepository.resolve(id, resolution);
        workflowRepository.addEvent(id, "RESOLVED", access.username(), resolution);
        outbox.enqueueResolution(id);

        return investigationService.find(id);
    }

    @Transactional
    public void comment(UUID id, WorkflowRequests.Comment request) {
        Investigation investigation = lockAndFind(id);
        requireUnresolved(investigation);

        workflowRepository.addEvent(id, "COMMENTED", access.username(), request.text().strip());
    }

    public List<InvestigationEvent> history(UUID id, long afterId, int size) {
        // Distinguish an existing investigation with no events from a missing ID.
        investigationService.find(id);
        return workflowRepository.history(id, afterId, size);
    }

    private Investigation lockAndFind(UUID id) {
        // The lock must be acquired before checking current ownership and status.
        // Otherwise a reassignment could race with an old assignee making a change.
        workflowRepository.lockInvestigation(id);
        return investigationService.find(id);
    }

    private void requireUnresolved(Investigation investigation) {
        if (investigation.status() == Investigation.Status.RESOLVED) {
            throw new WorkflowConflictException("Resolved investigations cannot be changed.");
        }
    }

    public static class WorkflowConflictException extends RuntimeException {

        public WorkflowConflictException(String message) {
            super(message);
        }
    }
}
