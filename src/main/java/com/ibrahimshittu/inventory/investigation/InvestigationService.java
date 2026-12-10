package com.ibrahimshittu.inventory.investigation;

import com.ibrahimshittu.inventory.security.InvestigationAccess;
import java.util.List;
import java.util.UUID;
import org.springframework.stereotype.Service;
import org.springframework.transaction.annotation.Transactional;

@Service
public class InvestigationService {

    private final InvestigationRepository repository;
    private final InvestigationAccess access;

    // Spring supplies the repository through this constructor (dependency injection).
    public InvestigationService(InvestigationRepository repository, InvestigationAccess access) {
        this.repository = repository;
        this.access = access;
    }

    @Transactional
    public Investigation create(CreateInvestigationRequest request) {
        access.requireManager();

        if (request.expectedQuantity().equals(request.countedQuantity())) {
            throw new NoDiscrepancyException();
        }

        return repository.insert(request);
    }

    public Investigation find(UUID id) {
        Investigation investigation = repository.find(id).orElseThrow(NotFoundException::new);
        access.requireAccess(investigation);

        return investigation;
    }

    public SearchResult search(String storeId, String sku, Investigation.Status status, int page, int size) {
        // The repository fetches one extra row to tell us whether another page exists.
        // Filter in SQL before pagination so hidden records cannot leak through pages.
        String visibleAssignee = access.isManager() ? null : access.username();
        List<Investigation> rows = repository.search(storeId, sku, status, page, size, visibleAssignee);
        boolean hasNext = rows.size() > size;
        int numberOfItems = Math.min(size, rows.size());
        List<Investigation> items = List.copyOf(rows.subList(0, numberOfItems));

        return new SearchResult(items, page, size, hasNext);
    }

    public record SearchResult(List<Investigation> items, int page, int size, boolean hasNext) {
    }

    public static class NotFoundException extends RuntimeException {
    }

    public static class NoDiscrepancyException extends RuntimeException {
    }
}
