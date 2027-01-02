ARG BUILD_FROM
FROM ${BUILD_FROM}

# samba-server: only smbd, for the network drive of the computers at home (no nmbd, no winbind)
RUN apk add --no-cache util-linux e2fsprogs e2fsprogs-extra exfatprogs ntfs-3g jq ffmpeg minidlna smartmontools samba-server rsync font-dejavu

WORKDIR /opt/nas_assistant
COPY app/requirements.txt app/requirements.txt
RUN pip install --no-cache-dir -r app/requirements.txt

COPY app app
COPY web web
COPY run.sh /run.sh
COPY nas-mount /usr/local/bin/nas-mount
RUN chmod a+x /run.sh /usr/local/bin/nas-mount

CMD [ "/run.sh" ]
