# Reusable storyboard

Use this as a private drafting aid. Do not print a worksheet on the slides. Work out the answer before laying out the first frame.

## One row per hard step

| Reader's question | What is already visible? | What changes on this click? | Which exact result feeds the next step? |
|---|---|---|---|
| Where did this value come from? | Original labeled inputs | Highlight the contributing entries and perform one operation | Named output, value and unit |
| What gets selected? | Every eligible alternative plus a near miss | Mark each one with the explicit decision rule | Selected IDs and the original objects they refer to |
| Could the method fail? | The same example with one input changed | Reapply the same rule; mark the first changed result | Show its downstream consequence |

Write a row only where omitting it would leave a real question. Use the diagram itself for a label such as “2 h”; do not add a sentence that merely repeats the label. Duplicate the scene when an explanation needs more room.

## Example: Which shipment can leave today?

**Toy facts.** One 8 kg parcel. Dispatch today requires parcel mass ≤ carrier limit. Among eligible carriers, choose the shortest total time. The two time estimates below are independent legs of each itinerary. These are invented service details.

| Carrier | Limit | Pickup | Travel |
|---|---:|---:|---:|
| Blue | 10 kg | 2 h | 3 h |
| Swift | 6 kg | 1 h | 2 h |
| Rail | 12 kg | 2 h | 4 h |

1. **Decision.** Draw the parcel and three named routes. Ask which carrier to book. Reuse these exact row positions on the next clicks.
2. **Eligibility.** Place “8 kg” beside each limit. Mark Blue ✓, Swift × and Rail ✓. Keep Swift visible in gray with “8 > 6 kg.” Do not conflate “fast” with “available.”
3. **Time.** For each eligible row, lay the pickup and travel segments on the same hours axis. Blue finishes at 2 + 3 = 5 h; Rail at 2 + 4 = 6 h. The segment lengths should match the numbers.
4. **Decision and meaning.** Outline Blue. The output is the carrier name; 5 h is its time estimate. Carry the carrier name to the dispatch form.
5. **One changed input.** Only if the boundary case matters, change the parcel to exactly 6 kg. Swift now passes the inclusive limit and wins at 3 h. Change no service time.

## Example: Why retrying a request can create a duplicate

Use this qualitative sequence when numbers would distract. Label it as a hypothetical service that records the request key and order together, retains that record across retries, and returns the recorded order for a duplicate key.

1. Place “customer,” “order service,” and “order record” in fixed columns. Pen in request R7 as it travels to the service.
2. Add Order 41 to the record; draw a broken return arrow. The order exists even though the customer has not received confirmation.
3. Duplicate the frame. The customer retries R7. Highlight R7 in the incoming request and on the saved record; return Order 41. The record still contains one order.
4. For comparison, replay that same retry in a service that inserts a fresh order on every request. Show Orders 41 and 42 side by side. The observable difference is one saved order versus two.

Use the lost reply to demonstrate why the lookup exists. A diagram of three boxes labeled “receive,” “process,” “respond” would hide that distinction.

## Technical insert: a variable set of candidates

When index, identity and score are easy to confuse, show one operation with tiny tensors before generalizing. For a simple dot-product lookup, give a query [1, 2]; candidate rows A = [1, 0] and B = [0, 2]. Highlight matching components; the scores are 1 and 4. The larger score is 4, its zero-based row index is 1, and the object retrieved from row 1 is B. These are three distinct outputs. Swap A and B consistently: the selected row becomes 0 and the selected object stays B. If a third candidate is added, the same operation yields three scores. Introduce a probability conversion only if the actual method uses one.
