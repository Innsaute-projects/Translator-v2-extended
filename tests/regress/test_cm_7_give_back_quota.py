"""BH-CM-7 (W2-7): a reserved /ask call is given back on the day it was reserved, and not after the day changed."""
from translatebot.stores.usage import AskConfigStore


def test_give_back_only_on_the_reservation_day(data_dir):
    store = AskConfigStore()
    assert store.use_daily_quota(206, 5) and store.use_daily_quota(206, 5)
    day = store.usage_day
    store.give_back_daily_quota(206, day)
    assert store.usage_counts == {206: 1}
    store.usage_day = "2000-01-01"  # the counters were reset for a new day meanwhile
    store.give_back_daily_quota(206, day)
    assert store.usage_counts == {206: 1}
