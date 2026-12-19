-- +goose Up
-- +goose StatementBegin
create table if not exists listening_goal (
    user_id varchar(255) not null primary key
        references user(id)
            on delete cascade
            on update cascade,
    weekly_minutes integer not null,
    updated_at datetime not null
);
-- +goose StatementEnd

-- +goose Down
-- +goose StatementBegin
drop table if exists listening_goal;
-- +goose StatementEnd
