FROM sonarsource/sonar-scanner-cli:12.3.0.4285_8.1.0

USER root

RUN mkdir -p /workspace /opt/codepulse/sonar \
    && chmod 0777 /workspace \
    && chmod 0755 /opt/codepulse/sonar

COPY sonar/sonar-project.properties /opt/codepulse/sonar/sonar-project.properties
RUN chmod 0644 /opt/codepulse/sonar/sonar-project.properties

COPY entrypoint.sh /usr/local/bin/codepulse-sandbox-entrypoint
RUN chmod 0755 /usr/local/bin/codepulse-sandbox-entrypoint

ENV SONAR_USER_HOME=/tmp/.sonar \
    NO_COLOR=1 \
    CODEPULSE_FILE_LIMIT_KB=262144

USER 1000:1000
WORKDIR /workspace
ENTRYPOINT ["/usr/local/bin/codepulse-sandbox-entrypoint"]
CMD ["sonar-scanner", "--version"]
