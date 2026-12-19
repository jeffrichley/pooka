# The core owns every wake

Every wake (a Schedule firing, an Item landing on a Queue, an Item finished, a Decision answered, a message from the Person, a webhook) is a durable record the core keeps, from pending to claimed to finished; no Agent ever acknowledges its own wake, and no Run ever sits waiting on the Person. We chose this over the existing assistant's model, where each fire is a message the agent must remember to ack, and over Runs that pause on a Decision, because forgotten acks and parked sessions were the assistant's worst failures, and a Run that cannot pause is what lets Pooka survive a restart or a sleeping laptop without losing or doubling work.

## Consequences

- A wake claimed but never finished is redelivered after a restart, and its Run is marked interrupted. A wake gets one retry: a second interruption marks it dead, and a dead wake becomes a Decision. A crashed worker counts as an interruption. We chose one retry over more because a Run that is cut off twice is broken, and retrying it again only loops (spec #55, story 30).
- A rate-limited Run is not an interruption. Its wake goes back to pending, not before the limit resets, and the wait does not use the retry.
- Missed clock slots collapse into one catch-up wake; a Schedule may say to skip a slot that is too late. One Run per Agent at a time; wakes during a Run collapse into one follow-up.
- The Item's status, or the outside system behind it, is what stops work being done twice, not the wake record.
- An Agent that needs the Person reports to its Lead, marks the Item blocked and carries on with what it can; the answer wakes the Lead, which routes the work again.
- Webhooks and Checks only add Items; polling and the Lead's catch-up Schedule stay as the backstop, so a lost webhook loses no work.
