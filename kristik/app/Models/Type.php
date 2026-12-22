<?php

namespace App\Models;

use Illuminate\Database\Eloquent\Model;

class Type extends Model
{
    public $timestamps = false;

    public function layouts()
    {
        return $this->hasMany('App\Models\MyLayout');
    }
}
