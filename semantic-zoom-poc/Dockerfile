FROM jgraph/drawio:32.8.0

COPY atlas-world.js /usr/local/tomcat/webapps/draw/plugins/atlas-world.js
COPY atlas-sidebar.js /usr/local/tomcat/webapps/draw/plugins/atlas-sidebar.js
COPY semantic-zoom.js /usr/local/tomcat/webapps/draw/plugins/semantic-zoom.js
COPY lesson-scenarios.js /usr/local/tomcat/webapps/draw/plugins/lesson-scenarios.js
COPY atlas-details.js /usr/local/tomcat/webapps/draw/plugins/atlas-details.js
COPY semantic-zoom-poc.drawio minion-runner-atlas.drawio open.html export-html.js /usr/local/tomcat/webapps/draw/atlas/
COPY --from=atlas_workspace ItAtlas.drawio /usr/local/tomcat/webapps/draw/atlas/ItAtlas.drawio
RUN --mount=type=bind,source=load-plugin.js,target=/tmp/atlas-load-plugin.js \
    --mount=type=bind,source=cache-filter.xml,target=/tmp/atlas-cache-filter.xml \
    cat /usr/local/tomcat/webapps/draw/plugins/atlas-world.js /tmp/atlas-load-plugin.js >> /usr/local/tomcat/webapps/draw/js/PostConfig.js && \
    sed -i '/<welcome-file-list>/e cat /tmp/atlas-cache-filter.xml' /usr/local/tomcat/webapps/draw/WEB-INF/web.xml
