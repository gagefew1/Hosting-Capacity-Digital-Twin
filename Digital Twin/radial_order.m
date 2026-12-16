function [order, parent, edgeIdx] = radial_order(G, rootId)

n = numnodes(G);
order   = zeros(n, 1);
newId   = zeros(n, 1);
parent  = zeros(n, 1);
edgeIdx = zeros(n, 1);

order(1) = rootId;  newId(rootId) = 1;
head = 1;  tail = 1;
while head <= tail
    u = order(head);
    for v = neighbors(G, u)'
        if newId(v) == 0
            tail = tail + 1;
            order(tail)   = v;
            newId(v)      = tail;
            parent(tail)  = head;
            edgeIdx(tail) = findedge(G, u, v);
        end
    end
    head = head + 1;
end
assert(tail == n, 'Network is not connected: %d of %d buses reached.', tail, n);
assert(numedges(G) == n - 1, 'Network is not radial (%d edges for %d buses).', numedges(G), n);
end
