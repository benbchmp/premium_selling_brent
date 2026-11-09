import blpapi
def session():
    o=blpapi.SessionOptions(); o.setServerHost("localhost"); o.setServerPort(8194)
    s=blpapi.Session(o); assert s.start() and s.openService("//blp/refdata"); return s
def _run(s,req):
    s.sendRequest(req); out=[]
    while True:
        ev=s.nextEvent(30000)
        for m in ev: out.append(m)
        if ev.eventType()==blpapi.Event.RESPONSE: return out
def bdh(s,secs,fields,start,end,**kw):
    svc=s.getService("//blp/refdata"); res={}; exc=[]
    for i in range(0,len(secs),25):
        r=svc.createRequest("HistoricalDataRequest")
        for x in secs[i:i+25]: r.getElement("securities").appendValue(x)
        for f in fields: r.getElement("fields").appendValue(f)
        r.set("startDate",start); r.set("endDate",end); r.set("periodicitySelection","DAILY")
        r.set("nonTradingDayFillOption","ACTIVE_DAYS_ONLY")
        for k,v in kw.items(): r.set(k,v)
        for m in _run(s,r):
            if not m.hasElement("securityData"): continue
            sd=m.getElement("securityData"); sec=sd.getElementAsString("security")
            if sd.hasElement("securityError"): exc.append((sec,"SECURITY_ERROR")); continue
            if sd.hasElement("fieldExceptions"):
                for fe in sd.getElement("fieldExceptions").values():
                    exc.append((sec,fe.getElementAsString("fieldId"),fe.getElement("errorInfo").getElementAsString("message")))
            d=res.setdefault(sec,{})
            for row in sd.getElement("fieldData").values():
                dt=row.getElementAsDatetime("date")
                for f in fields:
                    if row.hasElement(f): d.setdefault(f,{})[dt]=row.getElement(f).getValue()
    return res,exc
def bdp(s,secs,fields,overrides=None):
    svc=s.getService("//blp/refdata"); res={}; exc=[]
    for i in range(0,len(secs),100):
        r=svc.createRequest("ReferenceDataRequest")
        for x in secs[i:i+100]: r.getElement("securities").appendValue(x)
        for f in fields: r.getElement("fields").appendValue(f)
        for k,v in (overrides or {}).items():
            o=r.getElement("overrides").appendElement(); o.setElement("fieldId",k); o.setElement("value",v)
        for m in _run(s,r):
            if not m.hasElement("securityData"): continue
            for sd in m.getElement("securityData").values():
                sec=sd.getElementAsString("security")
                if sd.hasElement("securityError"): exc.append((sec,"SECURITY_ERROR")); continue
                if sd.hasElement("fieldExceptions"):
                    for fe in sd.getElement("fieldExceptions").values():
                        exc.append((sec,fe.getElementAsString("fieldId"),fe.getElement("errorInfo").getElementAsString("message")))
                fd=sd.getElement("fieldData"); d=res.setdefault(sec,{})
                for f in fields:
                    if fd.hasElement(f):
                        e=fd.getElement(f)
                        d[f]=[ [x.getElement(j).getValue() for j in range(x.numElements())] for x in e.values()] if e.isArray() else e.getValue()
    return res,exc
