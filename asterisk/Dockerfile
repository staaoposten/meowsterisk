FROM debian:trixie-slim
RUN apt-get update && apt-get install -y --no-install-recommends \
    build-essential curl wget ca-certificates patch pkg-config python3 bzip2 \
    libjansson-dev libedit-dev libxml2-dev uuid-dev libsqlite3-dev libssl-dev \
    libncurses-dev libsrtp2-dev unixodbc-dev libcurl4-openssl-dev \
    unixodbc odbc-postgresql diffutils file xz-utils && rm -rf /var/lib/apt/lists/*

ARG AST_VERSION=22.12.0
ARG AST_SHA256=f8b2ba98aac6c4ff3376bc0a2868bea6ed577ca684efb7ec739ae6e8ce6e35e2
# Limit peak memory on small hosts and keep bundled PJPROJECT errors visible.
ARG AST_BUILD_JOBS=1
RUN curl -fsSL "https://downloads.asterisk.org/pub/telephony/asterisk/releases/asterisk-${AST_VERSION}.tar.gz" -o /tmp/ast.tar.gz && \
    echo "$AST_SHA256  /tmp/ast.tar.gz" | sha256sum -c - && \
    mkdir /tmp/build && tar xzf /tmp/ast.tar.gz --strip-components=1 -C /tmp/build && \
    cd /tmp/build && ./configure --with-pjproject-bundled --with-unixodbc --with-srtp && \
    make menuselect.makeopts && \
    menuselect/menuselect --disable BUILD_NATIVE --enable CORE-SOUNDS-EN-ULAW menuselect.makeopts && \
    make -j"${AST_BUILD_JOBS:-1}" REALLY_QUIET= && make install && ldconfig && \
    for conf in acl ccss cel features indications stasis udptl; do cp "configs/samples/$conf.conf.sample" "/etc/asterisk/$conf.conf"; done && \
    for module in res_config_odbc res_srtp app_confbridge func_odbc; do \
        find /usr/lib* -name "$module.so" | grep -q . || exit 1; done && \
    cd / && rm -rf /tmp/build /tmp/ast.tar.gz && \
    useradd --system --home /var/lib/asterisk asterisk && \
    mkdir -p /var/run/asterisk && chown -R asterisk /var/*/asterisk /etc/asterisk
COPY asterisk/*.conf /etc/asterisk/
COPY asterisk/start.sh /start.sh
ENTRYPOINT ["/start.sh"]
