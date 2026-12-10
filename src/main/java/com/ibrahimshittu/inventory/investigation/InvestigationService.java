package com.ibrahimshittu.inventory.investigation;

import java.util.List;
import java.util.UUID;
import org.springframework.stereotype.Service;
import org.springframework.transaction.annotation.Transactional;

@Service
public class InvestigationService {
    private final InvestigationRepository repository;
    public InvestigationService(InvestigationRepository repository) { this.repository = repository; }

    @Transactional
    public Investigation create(CreateInvestigationRequest request) {
        if (request.expectedQuantity().equals(request.countedQuantity())) {
            throw new NoDiscrepancyException();
        }
        return repository.insert(request);
    }

    public Investigation find(UUID id) {
        return repository.find(id).orElseThrow(NotFoundException::new);
    }

    public SearchResult search(String storeId, String sku, Investigation.Status status, int page, int size) {
        var rows = repository.search(storeId, sku, status, page, size);
        boolean hasNext = rows.size() > size;
        return new SearchResult(List.copyOf(rows.subList(0, Math.min(size, rows.size()))), page, size, hasNext);
    }

    public record SearchResult(List<Investigation> items, int page, int size, boolean hasNext) { }
    public static class NotFoundException extends RuntimeException { }
    public static class NoDiscrepancyException extends RuntimeException { }
}
