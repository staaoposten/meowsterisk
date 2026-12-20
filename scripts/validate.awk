function fail(key) { print "Invalid " key > "/dev/stderr"; failed=1 }
function ip(s,    a,i) {
    if (split(s,a,".")!=4) return 0
    for(i=1;i<=4;i++) if(a[i]!~/^[0-9]+$/ || a[i]+0>255) return 0
    return 1
}
function host(s,    a,n,i) {
    if(s~/^[0-9.]+$/) return ip(s)
    n=split(s,a,".")
    for(i=1;i<=n;i++)
        if(length(a[i])>63 || a[i]!~/^[A-Za-z0-9]([A-Za-z0-9-]*[A-Za-z0-9])?$/) return 0
    return n>0 && length(s)<=253
}
function number(k,min,max) {
    if(v[k]!~/^[0-9]+$/ || v[k]+0<min || v[k]+0>max) fail(k)
}
BEGIN { FS="=" }
NR==FNR { keys[$1]=1; next }
/^($|#)/ { next }
{
    if(!($1 in keys) || $1 in v || NF!=2 || $2~/[^A-Za-z0-9:_,.@+\/-]/) fail("setting on line " FNR)
    v[$1]=$2
}
END {
    for(k in keys) if(!(k in v)) fail(k)
    if(v["BOT_TOKEN"]!~/^[0-9]+:[a-zA-Z0-9_-]+$/) fail("BOT_TOKEN")
    if(v["ADMIN_TELEGRAM_IDS"]!~/^[1-9][0-9]*(,[1-9][0-9]*)*$/) fail("ADMIN_TELEGRAM_IDS")
    if(v["OPEN_REGISTRATION"]!~/^(yes|no)$/) fail("OPEN_REGISTRATION")
    if(!host(v["SIP_HOST"])) fail("SIP_HOST")
    if(!ip(v["BIND_IP"])) fail("BIND_IP")
    if(split(v["PRIVATE_NET"],net,"/")!=2 || !ip(net[1]) || net[2]!~/^[0-9]+$/ || net[2]+0<8 || net[2]+0>29) fail("PRIVATE_NET")
    if(v["SIP_MODE"] ":" v["SIP_PROTOCOL"] !~ /^(tls:tcp|udp:udp)$/) fail("SIP_MODE or SIP_PROTOCOL")
    number("SIP_PORT",1024,65535)
    number("AMI_PORT",1024,65535)
    number("HTTP_PORT",1,65535)
    number("RTP_START",1024,65534)
    number("RTP_END",1025,65535)
    if(v["RTP_END"]-v["RTP_START"]<3 || v["RTP_START"]%2 || (v["SIP_PORT"]+0>=v["RTP_START"]+0 && v["SIP_PORT"]+0<=v["RTP_END"]+0)) fail("RTP range")
    number("ROOM_MINUTES",1,1440)
    number("ROOM_LIMIT",2,100)
    for(k in keys) if(k~/(PASSWORD|SECRET)$/ && (length(v[k])!=48 || v[k]!~/^[a-f0-9]+$/)) fail(k)
    if(v["CERT_MODE"]!~/^(self|existing|http|cloudflare)$/) fail("CERT_MODE")
    if(v["CERT_MODE"]~/^(http|cloudflare)$/ && (v["CERT_EMAIL"]!~/^.+@.+$/ || ip(v["SIP_HOST"]))) fail("ACME host or email")
    exit failed
}
