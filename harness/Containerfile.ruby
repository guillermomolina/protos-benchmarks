# THE LICENSED WORK IS PROVIDED UNDER THE TERMS OF THE ADAPTIVE PUBLIC LICENSE
# ("LICENSE") AS FIRST COMPLETED BY: Guillermo Adrián Molina.
# See LICENSE.TXT at the repository root.
#
# Official GraalVM Community 25.6.5.1, the same digest-pinned base as the
# Protos and JS/Python runners. The Ruby Maven embedding distribution is baked
# into this image during the explicit Podman build (never during measurement).
FROM ghcr.io/graalvm/jdk-community:25i6-25.0.5.1-ol10@sha256:5016769f3f06c9f19fb96b46cd7cae7a401c9d8661a22dcc4400b84cc3906fcd

USER root

RUN microdnf install -y \
    findutils diffutils git gzip shadow-utils tar unzip xz procps time \
    python3 util-linux-core && \
    microdnf install -y --enablerepo=ol10_codeready_builder \
    maven maven-unbound && \
    microdnf clean all

ENV PATH="${JAVA_HOME}/bin:${PATH}"
ENV MAVEN_OPTS="--enable-native-access=ALL-UNNAMED --sun-misc-unsafe-memory-access=allow"

# Fixed, published Maven distribution for the JVM embedding API: the Ruby
# runtime AND its standard-library resources are cached in a dedicated image
# path, unaffected by the host's mounted .m2 cache for the other languages.
COPY policy/ruby-peer.pom.xml /opt/protos-ruby-runtime/pom.xml
RUN mkdir -p /opt/protos-ruby-runtime/m2 && \
    mvn -q -U \
      -Dmaven.repo.local=/opt/protos-ruby-runtime/m2 \
      -f /opt/protos-ruby-runtime/pom.xml \
      dependency:build-classpath \
      -Dmdep.outputFile=/opt/protos-ruby-runtime/classpath.txt

RUN java -version 2>&1 | grep -F 'GraalVM CE 25.6.5.1' && \
    mvn -version | grep -F 'Apache Maven' && \
    command -v taskset && \
    test -s /opt/protos-ruby-runtime/classpath.txt && \
    grep -F '/dev/truffleruby/internal/runtime/40.1.1/' \
      /opt/protos-ruby-runtime/classpath.txt && \
    grep -F '/dev/truffleruby/internal/resources/40.1.1/' \
      /opt/protos-ruby-runtime/classpath.txt && \
    grep -F '/org/graalvm/truffle/truffle-api/25.6.5.1/' \
      /opt/protos-ruby-runtime/classpath.txt

ENV PROTOS_RUBY_IMAGE_CLASSPATH=/opt/protos-ruby-runtime/classpath.txt

RUN useradd --create-home --shell /bin/bash vscode
USER vscode
WORKDIR /workspaces/protos-benchmarks
