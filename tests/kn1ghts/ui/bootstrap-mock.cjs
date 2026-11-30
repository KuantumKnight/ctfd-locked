const event = {
  name: "KN1GHTS synthetic preview",
  start_at: "2026-12-27T03:30:00Z",
  end_at: null,
  server_now: "2026-12-26T03:30:00Z",
  state: "upcoming",
};

function fixtureAdapter() {
  return {
    next: {},
    async bootstrap() {
      const { status = 200, data = { event } } = this.next;
      if (status !== 200) {
        throw Object.assign(new Error("Synthetic fixture error"), { status });
      }
      return data;
    },
  };
}
module.exports = { event, fixtureAdapter };
