# Fix pagination boundaries and invalid page handling

The sample service returns one fewer item than requested for full pages. It also accepts page zero,
which produces surprising negative slicing behavior. Keep the public function one-based and make the
smallest implementation change that satisfies the existing contract.

## Acceptance Criteria

- A full page contains exactly `page_size` items when enough items remain.
- Page numbers below one raise `ValueError`.
- Existing pagination tests pass.
