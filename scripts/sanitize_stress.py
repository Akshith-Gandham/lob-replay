import re
maps=open("/proc/self/maps").read()
print("libasan loaded:", "libasan" in maps, " libubsan loaded:", "libubsan" in maps)
import random
from lobsim.engine import _book as cy, reference as py
rng=random.Random(7)
for stp in ("none","cancel_newest","cancel_oldest","cancel_both"):
    b=cy.LimitOrderBook(stp_mode=stp); r=py.LimitOrderBook(stp_mode=stp)
    live=[]; nid=1
    for i in range(150000):
        x=rng.random()
        if x<0.6 or not live:
            side=rng.choice(["buy","sell"]); kind=rng.choice(["gtc","gtc","gtc","ioc","fok","post","market"])
            price=rng.randint(95,105); q=rng.randint(1,9); tr=rng.randint(0,3)
            kw=dict(order_id=nid,side=side,price=price,quantity=q,timestamp=i,trader_id=tr,order_type="market" if kind=="market" else "limit",tif=kind if kind in("ioc","fok") else "gtc",post_only=kind=="post")
            nid+=1
            b.submit(cy.Order(**kw)); r.submit(py.Order(**kw)); live.append(kw["order_id"])
        elif x<0.85:
            oid=rng.choice(live); b.cancel(oid); r.cancel(oid)
        else:
            oid=rng.choice(live)
            try:
                if b.contains(oid):
                    q=rng.randint(1,3); b.modify_reduce(oid,q); r.modify_reduce(oid,q)
            except ValueError: pass
        if i%5000==0:
            assert b.bid_levels()==r.bid_levels() and b.ask_levels()==r.ask_levels()
            live=[o for o in live if b.contains(o)] or live[:1]
    assert b.bid_levels()==r.bid_levels()
    print(stp,"ok 150000 ops")
