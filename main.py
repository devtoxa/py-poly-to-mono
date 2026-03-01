import mido
from mido import MidiFile, MidiTrack, MetaMessage

def split_polyphony_by_layers(input_files, output_filename, target_bpm=120):
    target_ppq = 480 
    merged_midi = MidiFile(ticks_per_beat=target_ppq)
    
    # 1. 모든 메시지를 [절대시간, 종료시간, 메시지] 형태로 추출
    all_notes = []
    meta_events = []
    
    for file_path in input_files:
        mid = MidiFile(file_path)
        scale_factor = target_ppq / mid.ticks_per_beat
        
        for track in mid.tracks:
            abs_time = 0
            active_notes = {} # 현재 켜진 노트 추적 {note_num: start_abs_time}
            
            for msg in track:
                abs_time += msg.time
                scaled_abs_time = int(round(abs_time * scale_factor))
                
                if msg.type == 'note_on' and msg.velocity > 0:
                    active_notes[msg.note] = (scaled_abs_time, msg.velocity, msg.channel)
                elif msg.type == 'note_off' or (msg.type == 'note_on' and msg.velocity == 0):
                    if msg.note in active_notes:
                        start_t, vel, chan = active_notes.pop(msg.note)
                        # [시작시간, 종료시간, 메시지객체] 저장
                        all_notes.append({
                            'start': start_t,
                            'end': scaled_abs_time,
                            'note': msg.note,
                            'vel': vel,
                            'chan': chan
                        })
                elif msg.is_meta:
                    meta_events.append((scaled_abs_time, msg))

    # 시작 시간 순으로 모든 노트 정렬
    all_notes.sort(key=lambda x: x['start'])

    # 2. 레이어 배정 로직 (핵심!)
    # 각 레이어의 마지막 노트가 끝나는 시간을 저장하는 리스트
    layer_last_end_times = [] 
    # 각 트랙 객체를 담는 리스트
    tracks = []

    for note in all_notes:
        assigned = False
        
        # 기존 레이어 중 이 노트를 넣을 수 있는 곳(끝난 시간 <= 현재 시작 시간) 확인
        for i in range(len(layer_last_end_times)):
            if layer_last_end_times[i] <= note['start']:
                add_note_to_track(tracks[i], note, layer_last_end_times[i])
                layer_last_end_times[i] = note['end']
                assigned = True
                break
        
        # 넣을 곳이 없으면 새 레이어 생성
        if not assigned:
            new_t = MidiTrack()
            # 첫 트랙에만 템포 정보 삽입
            if len(tracks) == 0:
                tempo = mido.bpm2tempo(target_bpm)
                new_t.append(MetaMessage('set_tempo', tempo=tempo, time=0))
            
            add_note_to_track(new_t, note, 0)
            tracks.append(new_t)
            layer_last_end_times.append(note['end'])

    # 최종 미디 파일에 트랙들 추가
    for t in tracks:
        merged_midi.tracks.append(t)

    merged_midi.save(output_filename)
    print(f"✅ 총 {len(tracks)}개의 레이어로 분리 병합 완료: {output_filename}")

def add_note_to_track(track, note_data, last_end_time):
    """트랙에 노트를 절대 시간을 계산하여 추가하는 함수"""
    # 이전 노트 끝난 시점부터 현재 시작 시점까지의 간격(delta) 계산
    start_delta = note_data['start'] - last_end_time
    track.append(mido.Message('note_on', note=note_data['note'], 
                              velocity=note_data['vel'], time=start_delta, channel=note_data['chan']))
    
    # 현재 노트의 길이(duration)만큼 간격 설정
    duration = note_data['end'] - note_data['start']
    track.append(mido.Message('note_off', note=note_data['note'], 
                              velocity=0, time=duration, channel=note_data['chan']))

# 사용 예시
split_polyphony_by_layers(['test.mid'], 'result_layered.mid')